"""Download and hash-verify the official CosyVoice 300M-SFT snapshot."""
import concurrent.futures,hashlib,json,pathlib,urllib.parse,urllib.request
from range_download import download_ranges

ROOT=pathlib.Path(__file__).resolve().parents[1]
TARGET=ROOT/'models'/'cosyvoice'/'CosyVoice-300M-SFT'
REPO='iic/CosyVoice-300M-SFT';REVISION='master'
api=f'https://modelscope.cn/api/v1/models/{REPO}/repo/files?Revision={REVISION}&Recursive=true'
with urllib.request.urlopen(api,timeout=60) as response:metadata=json.load(response)
items=[item for item in metadata['Data']['Files'] if item['Type']=='blob' and (item['Path'] in {'cosyvoice.yaml','llm.pt','flow.pt','hift.pt','spk2info.pt','campplus.onnx','speech_tokenizer_v1.onnx'})]
required={'cosyvoice.yaml','llm.pt','flow.pt','hift.pt','spk2info.pt','campplus.onnx','speech_tokenizer_v1.onnx'}
if {item['Path'] for item in items}!=required:raise RuntimeError('Official model snapshot file inventory changed; refusing incomplete download.')
TARGET.mkdir(parents=True,exist_ok=True)
def digest(path):
    value=hashlib.sha256()
    with path.open('rb') as stream:
        while chunk:=stream.read(1024*1024):value.update(chunk)
    return value.hexdigest()
def fetch(item):
    name=item['Path'];target=TARGET/name;expected=item['Sha256'];size=int(item['Size'])
    if not target.exists() or target.stat().st_size!=size or digest(target)!=expected:
        part=pathlib.Path(str(target)+'.part')
        url=f'https://modelscope.cn/models/{REPO}/resolve/{REVISION}/{urllib.parse.quote(name)}'
        print(f'Downloading {name} ({size//1048576} MiB)',flush=True)
        if size>64*1024*1024:download_ranges(url,part,size)
        else:
            with urllib.request.urlopen(url,timeout=120) as response,part.open('wb') as output:
                while chunk:=response.read(1024*1024):output.write(chunk)
        if part.stat().st_size!=size or digest(part)!=expected:raise ValueError('CosyVoice model checksum mismatch: '+name)
        part.replace(target)
    return {'name':name,'sha256':expected,'bytes':size}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:files=list(pool.map(fetch,items))
(TARGET/'manifest.json').write_text(json.dumps({'repository':REPO,'revision':REVISION,'weightsLicense':'See official ModelScope model card','codeLicense':'Apache-2.0','files':files},ensure_ascii=False,indent=2),encoding='utf-8')
print('Official CosyVoice SFT model downloaded and verified.',flush=True)
