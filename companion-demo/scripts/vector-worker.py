"""Local-only embeddings and persistent Qdrant. JSONL IPC; no conversation logging."""
import hashlib
import json
import os
import pathlib
import sys
import site
import uuid

sys.stdin.reconfigure(encoding='utf-8', errors='strict')
sys.stdout.reconfigure(encoding='utf-8')

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor' / 'vector'))
site.addsitedir(str(ROOT / 'vendor' / 'vector'))
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
os.environ['TOKENIZERS_PARALLELISM'] = 'false'
COLLECTION = 'companion_bge_small_zh_v1_5_512'

def emit(data):
    print(json.dumps(data, ensure_ascii=True), flush=True)

try:
    from fastembed import TextEmbedding
    from qdrant_client import QdrantClient, models
    model = TextEmbedding(model_name='BAAI/bge-small-zh-v1.5', specific_model_path=str(ROOT / 'models' / 'memory-embedding'), threads=2, local_files_only=True)
    client = QdrantClient(path=sys.argv[1])
    if not client.collection_exists(COLLECTION):
        client.create_collection(COLLECTION, vectors_config=models.VectorParams(size=512, distance=models.Distance.COSINE))
    known = {}
    offset = None
    while True:
        points, offset = client.scroll(COLLECTION, limit=256, offset=offset, with_payload=True, with_vectors=False)
        known.update({str(p.id): p.payload['hash'] for p in points})
        if offset is None:
            break
    emit({'event': 'ready', 'indexed': len(known)})
except Exception:
    emit({'event': 'startup-error', 'error': '本地向量模型或索引未就绪，请检查依赖、模型和数据库目录占用。'})
    sys.exit(1)

for line in sys.stdin:
    request = {}
    try:
        request = json.loads(line)
        if request['op'] == 'sync':
            desired = {}
            for document in request['documents']:
                text = document['text']
                for start in range(0, len(text), 450):
                    chunk = text[start:start+500]
                    key = str(uuid.uuid5(uuid.NAMESPACE_URL, document['id'] + ':' + str(start)))
                    desired[key] = {'source': document['id'], 'hash': hashlib.sha256(chunk.encode()).hexdigest(), 'text': chunk}
            removed = list(set(known) - set(desired))
            if removed:
                client.delete(COLLECTION, points_selector=models.PointIdsList(points=removed), wait=True)
                for key in removed:
                    known.pop(key, None)
            changed = [(key,d) for key,d in desired.items() if known.get(key) != d['hash']]
            for start in range(0,len(changed),16):
                batch = changed[start:start+16]
                vectors = list(model.embed([d['text'] for _,d in batch]))
                client.upsert(COLLECTION, points=[models.PointStruct(id=key, vector=v.tolist(), payload={'source':d['source'], 'hash':d['hash']}) for (key,d),v in zip(batch,vectors)], wait=True)
                known.update({key:d['hash'] for key,d in batch})
            emit({'id':request['id'], 'indexed':len(known), 'updated':len(changed), 'removed':len(removed)})
        elif request['op'] == 'search':
            vector = next(model.query_embed(request['query'][:2000])).tolist()
            points = client.query_points(COLLECTION, query=vector, limit=40, with_payload=True, score_threshold=.5).points
            scores = {}
            for point in points:
                source = point.payload['source']
                scores[source] = max(scores.get(source,0),float(point.score))
            emit({'id':request['id'],'matches':[{'id':key,'similarity':value} for key,value in scores.items()]})
        else:
            raise ValueError('unknown_operation')
    except Exception:
        if os.environ.get('VECTOR_DEBUG') == '1':
            import traceback
            traceback.print_exc(file=sys.stderr)
        emit({'id':request.get('id'), 'error':'本地向量操作失败；关键词检索仍可使用。'})
client.close()
