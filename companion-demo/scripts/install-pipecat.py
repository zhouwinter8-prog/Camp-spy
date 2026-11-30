import os
import pathlib
import subprocess
import sys
root=pathlib.Path(__file__).resolve().parents[1]
build=root/'vendor'/'pipecat-build'
bundled=root/'vendor'/'chattts-runtime'/'Scripts'/'python.exe'
python=os.environ.get('PIPECAT_PYTHON') or (str(bundled) if bundled.exists() else sys.executable)
subprocess.check_call([python,'-m','pip','install','--no-cache-dir','--target',str(build),'setuptools==84.2.1','wheel==0.48.0'])
environment=dict(os.environ)
environment['PYTHONPATH']=str(build)
subprocess.check_call([python,'-m','pip','install','--no-cache-dir','--no-build-isolation','--target',str(root/'vendor'/'pipecat'),'-r',str(root/'scripts'/'pipecat-lock.txt')],env=environment)
