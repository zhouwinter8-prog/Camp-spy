"""Download model files only. No user records are read."""
import json
import os
import pathlib
import sys
import site
import hashlib
import urllib.request
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor' / 'vector'))
site.addsitedir(str(ROOT / 'vendor' / 'vector'))
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
cache = ROOT / 'models' / 'memory-embedding'
cache.mkdir(parents=True, exist_ok=True)
revision = '46fbe35fd4374a00fee7de77dfddaeb6dd6a2c59'
repo = 'Qdrant/bge-small-zh-v1.5'
with urllib.request.urlopen(f'https://huggingface.co/api/models/{repo}/revision/{revision}?blobs=true', timeout=30) as response:
    metadata = json.load(response)
files = []
for item in metadata['siblings']:
    name = item['rfilename']
    if name in ['.gitattributes', 'README.md']:
        continue
    target = cache / name
    digest = item.get('lfs', {}).get('sha256')
    if not target.exists() or (digest and hashlib.sha256(target.read_bytes()).hexdigest() != digest):
        print('Downloading ' + name, flush=True)
        with urllib.request.urlopen(f'https://huggingface.co/{repo}/resolve/{revision}/{name}',timeout=120) as response, open(str(target)+'.part','wb') as output:
            while chunk := response.read(1024*1024):
                output.write(chunk)
        pathlib.Path(str(target)+'.part').replace(target)
    actual = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest and actual != digest:
        raise ValueError('Model checksum mismatch')
    files.append({'name':name,'sha256':actual,'bytes':target.stat().st_size})
from fastembed import TextEmbedding
model = TextEmbedding(model_name='BAAI/bge-small-zh-v1.5', specific_model_path=str(cache), threads=2, local_files_only=True)
assert len(next(model.embed(['向量模型安装检查']))) == 512
(cache / 'manifest.json').write_text(json.dumps({'model':'BAAI/bge-small-zh-v1.5','dimensions':512,'license':'MIT','fastembed':'0.9.1','revision':revision,'repository':repo,'files':files},indent=2),encoding='utf-8')
print('Chinese embedding model ready: 512 dimensions')
