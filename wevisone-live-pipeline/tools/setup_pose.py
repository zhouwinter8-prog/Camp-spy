"""Install lightweight RTMPose runtime and cache official ONNX models locally."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from assistant.config import ROOT

MODELS={
 'det':'https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/yolox_tiny_8xb8-300e_humanart-6f3252f9.zip',
 'pose':'https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/rtmpose-s_simcc-body7_pt-body7_420e-256x192-acd4a1ef_20230504.zip'}


def main():
    deps=ROOT/'runtime/pose-deps';deps.mkdir(parents=True,exist_ok=True);sys.path.insert(0,str(deps))
    wanted={'rtmlib':'rtmlib==0.0.16','onnxruntime':'onnxruntime>=1.19,<2','numpy':'numpy>=1.26,<3','cv2':'opencv-python>=4.8,<5','tqdm':'tqdm>=4,<5'}
    missing=[package for module,package in wanted.items() if importlib.util.find_spec(module) is None]
    if missing:subprocess.run([sys.executable,'-m','pip','install','--no-deps','--target',str(deps),*missing],check=True)
    folder=ROOT/'runtime/pose-models';folder.mkdir(parents=True,exist_ok=True);manifest={}
    for name,url in MODELS.items():
        target=folder/(name+'.onnx')
        if not target.is_file():
            archive=folder/(name+'.zip')
            print('Downloading',name,flush=True)
            with urllib.request.urlopen(url,timeout=60) as response,archive.open('wb') as output:shutil.copyfileobj(response,output)
            with zipfile.ZipFile(archive) as zipped:
                candidates=[m for m in zipped.infolist() if m.filename.endswith('.onnx')]
                if len(candidates)!=1 or candidates[0].file_size>256*1024*1024:raise RuntimeError('unexpected model archive')
                temporary=target.with_suffix('.tmp')
                with zipped.open(candidates[0]) as source,temporary.open('wb') as output:shutil.copyfileobj(source,output)
                temporary.replace(target)
            archive.unlink()
        manifest[name]=dict(url=url,sha256=hashlib.sha256(target.read_bytes()).hexdigest(),bytes=target.stat().st_size)
    (folder/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print('RTMPose ONNX setup complete:',folder)


if __name__=='__main__':main()
