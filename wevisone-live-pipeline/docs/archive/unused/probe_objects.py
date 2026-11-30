"""Single dev-only CPU candidate probe. No GPU and no local model download."""
import json
import os
import signal
import time
from pathlib import Path
import modal
ROOT = Path(__file__).resolve().parent
from assistant.cloud.budget import budget
image = modal.Image.debian_slim(python_version='3.11').apt_install('libgl1', 'libglib2.0-0').pip_install('torch==2.6.0', 'torchvision==0.21.0', index_url='https://download.pytorch.org/whl/cpu').pip_install('ultralytics==8.3.253', 'openai-clip==1.0.1', 'numpy<2').run_commands('mkdir -p /opt && cd /opt && python -c "from ultralytics import YOLOWorld; import clip; YOLOWorld(\'yolov8s-worldv2.pt\'); clip.load(\'ViT-B/32\',device=\'cpu\')"').add_local_file(str(ROOT / 'object_detector.py'), '/opt/object_detector.py', copy=True)
app = modal.App('irisview-cpu-object-probe')

@app.cls(image=image, cpu=2, memory=4096, timeout=120, max_containers=1, retries=0, scaledown_window=5)
class Objects:

    @modal.enter()
    def load(self):
        import sys
        sys.path.insert(0, '/opt')
        from object_detector import ObjectDetector
        self.detector = ObjectDetector(['restroom sign', 'toilet icon', 'exit sign', 'ATM machine', 'charging station', 'wash basin'])

    @modal.method()
    def scan(self, frames):
        return [dict(frame_id=f['frame_id'], source_ts=f['source_ts'], **self.detector.detect(f['jpeg'])) for f in frames]
if __name__ == '__main__':
    folder = ROOT / 'runtime/refactor/p4-objects'
    budget(folder, 'P4 YOLO World small CPU dev probe', [60, 240], ['14 uniformly spaced dev frames', 'first failure', '295s wall'], cost=[0.003, 0.025])
    if (folder / 'started.json').exists():
        raise RuntimeError('probe already started')
    (folder / 'started.json').write_text(json.dumps(dict(at=time.time())))
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('295s wall')))
    signal.alarm(295)
    cache = json.loads((ROOT / 'runtime/refactor/p1-cpu/ocr-cache.json').read_text())
    print(type(cache), flush=True)
    frames = cache['frames'] if isinstance(cache, dict) else cache
    selected = [dict(frame_id=f['frame_id'], source_ts=f['source_ts'], jpeg=Path(f['frame_path']).read_bytes()) for f in frames[::6]]
    with app.run():
        (folder / 'app.json').write_text(json.dumps(dict(app_id=app.app_id)))
        r = Objects().scan.remote(selected)
        (folder / 'results.json').write_text(json.dumps(r, indent=2))
        print(r, flush=True)
    signal.alarm(0)
