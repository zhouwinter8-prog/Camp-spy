"""Fetch the pinned official ChatTTS safetensors snapshot, without reading user data."""
import concurrent.futures
import hashlib
import json
import pathlib
import urllib.request
from range_download import download_ranges

ROOT=pathlib.Path(__file__).resolve().parents[1]
TARGET=ROOT/'models'/'chattts'
REPO='2Noise/ChatTTS'
REVISION='1a3c04a8b0651689bd9242fbb55b1f4b5a9aef84'
TARGET.mkdir(parents=True,exist_ok=True)
with urllib.request.urlopen(f'https://huggingface.co/api/models/{REPO}/revision/{REVISION}?blobs=true',timeout=30) as response:
    metadata=json.load(response)

def digest(path):
    value=hashlib.sha256()
    with path.open('rb') as source:
        while block:=source.read(1024*1024):
            value.update(block)
    return value.hexdigest()

def download(item):
    name=item['rfilename']
    target=TARGET/name
    target.parent.mkdir(parents=True,exist_ok=True)
    expected=item.get('lfs',{}).get('sha256')
    if not target.exists() or (expected and digest(target)!=expected):
        part=pathlib.Path(str(target)+'.part')
        url=f'https://huggingface.co/{REPO}/resolve/{REVISION}/{name}'
        print('Downloading '+name,flush=True)
        if item['size']>100*1024*1024:
            download_ranges(url,part,item['size'])
        else:
            with urllib.request.urlopen(url,timeout=120) as response:
                with part.open('wb') as output:
                    while block:=response.read(1024*1024):output.write(block)
        if expected and digest(part)!=expected:raise ValueError('Model checksum mismatch: '+name)
        part.replace(target)
    checksum=digest(target)
    return {'name':name,'sha256':checksum,'bytes':target.stat().st_size}

items=[item for item in metadata['siblings'] if item['rfilename'].endswith(('.safetensors','.yaml','.json'))]
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    files=list(pool.map(download,items))
(TARGET/'manifest.json').write_text(json.dumps({'repository':REPO,'revision':REVISION,'weightsLicense':'CC-BY-NC-4.0','codeLicense':'AGPL-3.0','files':files},indent=2),encoding='utf-8')
print('Pinned ChatTTS models downloaded and verified',flush=True)
