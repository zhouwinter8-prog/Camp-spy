"""Offline workload admission count using saved, real 1920/4-core PP-OCR evidence."""
import json,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from assistant.pipeline import Pipeline
from assistant.understanding.text_classifier import text_key
from assistant.perception.tracking import text_similarity
P=ROOT.parent/'live-pipeline';small=ROOT.parent/'live-pipeline-small/eval/small_models/result-4.json'
rows=[r for r in json.loads(small.read_text())['ocr'] if r['config']=='1920' and r['source']=='main']
with tempfile.TemporaryDirectory() as d:
 p=Pipeline(Path(d),300,backend=object());p.memory.add_intent(dict(kind='按名称查找', rule=dict(categories=[], canonical_contains='吉野家'), queries=[]),'找吉野家');p.agent.add('奶茶店');p.agent.add('厕所标识')
 texts=set();precise=set();boards=set();regions=0
 for row in rows:
  fid=round(row['ts']*2)+1;frame=dict(frame_id=fid,source_ts=row['ts'],frame_path=str(P/f'runtime/unify-a2/live/frames/{fid:05d}.jpg'),original_path=str(P/f'runtime/unify-a2/live/originals/{fid:05d}.jpg'),original_size=[1920,1080])
  if not Path(frame['frame_path']).exists():raise FileNotFoundError(frame['frame_path'])
  detections=[]
  for item in row['items']:
   b=item['box'];detections.append(dict(text=item['text'],confidence=item['confidence'],box=[min(v[0] for v in b)/2,min(v[1] for v in b)/2,max(v[0] for v in b)/2,max(v[1] for v in b)/2]))
  p.observe(frame,detections,[])
  for tid,item in list(p.fast_pending.items()):
   eid=p.entity_table[tid].get('entity_id',tid)
   if not any(text_similarity(item['text'],old)>=.55 for old in p.classified_texts.get(eid,set())):
    texts.add(text_key(item['text']));p.classified_texts.setdefault(eid,set()).add(text_key(item['text']))
  p.fast_pending.clear()
  precise.update(p.scheduler.pending)
  p.memory.event('workload_candidates',dict(items=[dict(tid=tid,relevance=i['relevance'],text=i['view']['text']) for tid,i in p.scheduler.pending.items()]))
  if p.ground_pending:
   boards.add(fid);regions += len(p.ground_pending[-1]['board_regions'])
  p.ground_pending.clear()
 print([(i['view']['text'],i['relevance']) for i in p.scheduler.pending.values()])
 result=dict(source=str(small),frames=len(rows),unique_admitted_classifications=len(texts),precision_tracks=len(precise),candidate_board_frames=len(boards),candidate_board_regions=regions,texts=sorted(texts),precision_track_ids=sorted(precise),assumptions=['All admitted text variants charged once globally; entity similarity suppression as production.','No service-delay coalescing savings assumed.','Includes every admitted low-confidence track once; cached original-frame tracking and actual 1920/4-core OCR.'])
 (ROOT/'eval/merge/workload.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in result.items() if k not in ['texts','precision_track_ids']},ensure_ascii=False));p.memory.close()
