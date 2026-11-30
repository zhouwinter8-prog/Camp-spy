"""Reuse installed Torch read-only; keep new packages in a separate venv."""
import pathlib,subprocess,sys,venv
ROOT=pathlib.Path(__file__).resolve().parents[1]
target=ROOT/'vendor'/'sensevoice-runtime'
shared=ROOT/'vendor'/'chattts-runtime'/'Lib'/'site-packages'
if not (shared/'torch').exists():raise SystemExit('Install the existing ChatTTS runtime first (shared Torch dependency).')
if not (target/'Scripts'/'python.exe').exists():venv.create(target,with_pip=True)
(target/'Lib'/'site-packages'/'shared-torch.pth').write_text(str(shared)+'\n',encoding='utf-8')
subprocess.run([str(target/'Scripts'/'python.exe'),'-m','pip','install','--index-url','https://pypi.org/simple','funasr==1.4.14','librosa==0.11.0'],check=True)
