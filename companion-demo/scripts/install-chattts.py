"""Windows/Python 3.12 CUDA 12.4 runtime, isolated from ASR/vector/Pipecat."""
import hashlib,json,pathlib,re,subprocess,sys,urllib.request,venv
from range_download import download_ranges
ROOT=pathlib.Path(__file__).resolve().parents[1]
ENV=ROOT/'vendor'/'chattts-runtime';PYTHON=ENV/'Scripts'/'python.exe'
if sys.version_info[:2]!=(3,12) or sys.platform!='win32':raise SystemExit('This installer targets Windows Python 3.12; configure CHATTTS_PYTHON for another platform.')
if not PYTHON.exists():venv.create(ENV,with_pip=True)
def pip(*args):subprocess.run([str(PYTHON),'-m','pip',*args],cwd=ROOT,check=True)
pip('install','--no-cache-dir','setuptools==78.1.0','wheel==0.45.1')
for name in ['torch','torchaudio']:
    with urllib.request.urlopen(f'https://download.pytorch.org/whl/cu124/{name}/',timeout=30) as r:html=r.read().decode()
    links=[x for x in re.findall(r'href="([^"]+)"',html) if '2.6.0%2Bcu124-cp312-cp312-win_amd64.whl' in x]
    if len(links)!=1:raise ValueError('Official wheel not found')
    url,expected=links[0].split('#sha256=');target=ROOT/'data'/'chattts-wheel'/f'{name}-2.6.0+cu124-cp312-cp312-win_amd64.whl'
    def digest():
        value=hashlib.sha256()
        with target.open('rb') as source:
            while block:=source.read(1048576):value.update(block)
        return value.hexdigest()
    if not target.exists():
        with urllib.request.urlopen(urllib.request.Request(url,headers={'Range':'bytes=0-0'}),timeout=30) as r:size=int(r.headers['Content-Range'].split('/')[-1])
        download_ranges(url,target,size)
    if digest()!=expected:raise ValueError('Wheel checksum mismatch: '+name)
    pip('install','--no-cache-dir','--no-deps',str(target))
pip('install','--no-cache-dir','--no-build-isolation','-r','scripts/chattts-requirements.txt')
pip('check')
with (ROOT/'scripts'/'chattts-lock.txt').open('w',encoding='utf-8') as output:subprocess.run([str(PYTHON),'-m','pip','list','--format=freeze'],stdout=output,check=True)
(ENV/'runtime-ready.json').write_text(json.dumps({'torch':'2.6.0+cu124','ChatTTS':'0.2.5'}),encoding='utf-8')
print('ChatTTS runtime installed; next: npm run chattts:model')
