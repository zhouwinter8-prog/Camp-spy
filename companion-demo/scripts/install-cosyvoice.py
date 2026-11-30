"""Prepare an isolated Windows/CUDA CosyVoice inference runtime."""
import json,pathlib,subprocess,sys,venv

ROOT=pathlib.Path(__file__).resolve().parents[1]
ENV=ROOT/'vendor'/'cosyvoice-env';PYTHON=ENV/'Scripts'/'python.exe'
if sys.platform!='win32' or sys.version_info[:2]!=(3,12):
    raise SystemExit('CosyVoice setup currently targets Windows Python 3.12.')
if not PYTHON.exists():venv.create(ENV,with_pip=True)
def pip(*args):subprocess.run([str(PYTHON),'-m','pip',*args],cwd=ROOT,check=True)
wheel_dir=ROOT/'data'/'chattts-wheel'
for name in ('torch-2.6.0+cu124-cp312-cp312-win_amd64.whl','torchaudio-2.6.0+cu124-cp312-cp312-win_amd64.whl'):
    wheel=wheel_dir/name
    if not wheel.exists():raise SystemExit(f'Missing verified local CUDA wheel: {wheel}')
    pip('install','--no-cache-dir','--no-deps',str(wheel))
# The worker uses CosyVoice inference only. Whisper is an optional training/demo
# dependency in the upstream requirements and its legacy sdist does not build
# on Python 3.12 without setuptools; keep it out of this minimal runtime.
pip('install','--no-cache-dir','numpy==1.26.4','transformers==4.51.3','onnxruntime==1.18.0','modelscope==1.20.0','hyperpyyaml==1.2.3','conformer==0.3.2','diffusers==0.29.0','x-transformers==2.11.24','inflect==7.3.1','soundfile==0.12.1','wetext==0.0.4','librosa==0.10.2','pyworld==0.3.4','omegaconf==2.3.0','protobuf==4.25.8')
pip('check')
torch=subprocess.run([str(PYTHON),'-c','import json,torch; print(json.dumps({"torch":torch.__version__,"cuda":torch.cuda.is_available()}))'],capture_output=True,text=True,check=True)
runtime=json.loads(torch.stdout.strip().splitlines()[-1])
if not runtime['cuda']:raise SystemExit('CosyVoice GPU runtime did not detect CUDA; refusing to mark it ready.')
(ENV/'runtime-ready.json').write_text(json.dumps(runtime),encoding='utf-8')
print('CosyVoice isolated CUDA runtime installed.',flush=True)
