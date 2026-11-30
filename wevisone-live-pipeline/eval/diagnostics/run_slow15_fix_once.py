"""One fresh paced inference session, native overlays and genuine desktop capture."""
import sys
import json
import time
import os
import subprocess
import signal
import urllib.request
import threading
import hashlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.cloud.budget import budget
import argparse
p = argparse.ArgumentParser()
p.add_argument('--root', type=Path, default=ROOT)
p.add_argument('--name', required=True)
a = p.parse_args()
CODE = a.root.resolve()
(CODE / 'runtime').mkdir(exist_ok=True)
folder = ROOT / 'runtime/slow15-fix' / a.name
if (folder / 'started.json').exists():
    raise RuntimeError('Already run: no video retuning/replay inference')
if a.name == 'repaired':
    preflight = json.loads((ROOT / 'runtime/slow15-fix/repaired-preflight.json').read_text())
    if not preflight['passes']:
        raise RuntimeError('Capacity gate failed')
    os.environ['SLOW15_TEXT_EVAL'] = '1'
config = json.loads((ROOT / 'eval/native_tasks.json').read_text())
budget(folder, 'slow15 single native inference', [100, 280], ['one 40s source / 60s paced input', 'first inference error', 'app stop at280s from driver start', 'bridge285s', 'worker295s', 'baseline capacity exception explicitly authorized by user 启动; repaired run still preflight gated'], cost=[0.04, 0.16], gpu='one A10G BF16, both models co-resident', input_width=1920, input_fps=2, slowdown=1.5, text_eval_gpu_estimate_s=4 if a.name == 'repaired' else 0)
(folder / 'started.json').write_text(json.dumps(dict(at=time.time(), **config)))
(folder / 'source-freeze.json').write_text(json.dumps({str(p.relative_to(CODE)): hashlib.sha256(p.read_bytes()).hexdigest() for p in list(CODE.glob('*.py')) + [CODE / 'glasses/src/index.js', CODE / 'taxonomy.json']}, indent=2))
log = (folder / 'bridge-console.log').open('w')
proc = None
rec = None
finished = threading.Event()
modal = str(Path.home() / '.local/share/uv/tools/modal/bin/modal')

def stop_app():
    if (folder / 'modal-app.json').exists():
        app_id = json.loads((folder / 'modal-app.json').read_text())['app_id']
        r = subprocess.run([modal, 'app', 'stop', '--yes', app_id], capture_output=True, text=True, timeout=18)
        (folder / 'stop-app.log').write_text(r.stdout + r.stderr)

def watchdog():
    if not finished.wait(280):
        try:
            stop_app()
        except Exception as e:
            (folder / 'watchdog-error.txt').write_text(str(e))
threading.Thread(target=watchdog, daemon=True).start()

def request(route, data=None):
    raw = None if data is None else json.dumps(data).encode()
    with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:18765' + route, data=raw, headers={'Content-Type': 'application/json'}), timeout=5) as r:
        return json.load(r)
try:
    proc = subprocess.Popen([sys.executable, str(ROOT / 'eval/instrument_server.py'), str(CODE), '--seconds', '285', '--run-dir', str(folder), '--source', config['source']], cwd=CODE, stdout=log, stderr=log)
    deadline = time.monotonic() + 180
    while True:
        if proc.poll() is not None:
            raise RuntimeError('bridge exited')
        try:
            s = request('/state')
            if s['status'] == 'error':
                raise RuntimeError(s)
            if s.get('backend_ready'):
                break
        except (OSError, urllib.error.URLError):
            pass
        if time.monotonic() > deadline:
            raise TimeoutError('warmup')
        time.sleep(0.4)
    request('/command', {'text': config['request']})
    subprocess.run([sys.executable, str(ROOT / 'capture_native.py'), str(folder / 'native-before.png')], check=True)
    env = dict(os.environ, DISPLAY=':99', XAUTHORITY='/tmp/xvfb-run.oYqxCw/Xauthority')
    capture = (folder / 'capture.log').open('w')
    rec = subprocess.Popen(['ffmpeg', '-v', 'warning', '-f', 'x11grab', '-framerate', '6', '-video_size', '642x562', '-i', ':99+300,160', '-an', '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '22', '-threads', '1', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-y', str(folder / 'simulator-inference.mp4')], env=env, stderr=capture)
    result = subprocess.run([sys.executable, str(ROOT / 'feed_video.py'), config['source'], '--seconds', '40', '--width', '1920', '--slowdown', '1.5'], cwd=ROOT, capture_output=True, text=True, timeout=75)
    (folder / 'feed.log').write_text(result.stdout + result.stderr)
    result.check_returncode()
    request('/eof', {'end': True})
    deadline = time.monotonic() + 120
    while True:
        s = request('/state')
        if s['status'] in ['stopped', 'error']:
            break
        if time.monotonic() > deadline:
            raise TimeoutError('drain')
        time.sleep(0.5)
    time.sleep(3)
    (folder / 'final-state.json').write_text(json.dumps(request('/state'), ensure_ascii=False, indent=2))
    subprocess.run([sys.executable, str(ROOT / 'capture_native.py'), str(folder / 'native-after.png')], check=True)
    if s['status'] == 'error':
        raise RuntimeError(s)
finally:
    if rec and rec.poll() is None:
        rec.send_signal(signal.SIGINT)
        rec.wait(timeout=10)
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    try:
        stop_app()
    finally:
        finished.set()
    log.close()
    (folder / 'driver-finished.json').write_text(json.dumps(dict(at=time.time())))
