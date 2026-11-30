"""Exactly one dev40 end-to-end pass and genuine SDK desktop capture."""
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.cloud.budget import budget
import hashlib
freeze = json.loads((ROOT / 'eval/frozen2.json').read_text())
for name, digest in freeze['sha256'].items():
    if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
        raise RuntimeError('changed frozen source ' + name)
folder = ROOT / 'runtime/refactor2/native'
if (folder / 'started.json').exists():
    raise RuntimeError('P5 already started; never rerun dev full pass')
budget(folder, 'R3 single native dev40 two-stage pass', [90, 240], ['40s input once + drain', 'first error', 'worker295s', 'bridge260s'], gpu='single A10G BF16', cost=[0.03, 0.12])
(folder / 'started.json').write_text(json.dumps(dict(at=time.time())))
source = json.loads((ROOT / 'eval/datasets.json').read_text())['dev']['source']
log = (folder / 'bridge-console.log').open('w')
proc = subprocess.Popen([sys.executable, str(ROOT / 'server.py'), '--seconds', '260', '--run-dir', str(folder), '--source', source], cwd=ROOT, stdout=log, stderr=log)
rec = None
url = 'http://127.0.0.1:18765'

def request(route, data=None):
    raw = None if data is None else json.dumps(data).encode()
    with urllib.request.urlopen(urllib.request.Request(url + route, data=raw, headers={'Content-Type': 'application/json'}), timeout=5) as r:
        return json.load(r)
try:
    deadline = time.monotonic() + 150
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
            raise TimeoutError('backend warmup')
        time.sleep(0.5)
    for text in json.loads((ROOT / 'eval/datasets.json').read_text())['dev']['intents']:
        request('/command', {'text': text})
    subprocess.run([sys.executable, str(ROOT / 'capture_native.py'), str(folder / 'native-before.png')], check=True)
    env = dict(os.environ, DISPLAY=':99', XAUTHORITY='/tmp/xvfb-run.oYqxCw/Xauthority')
    capture = (folder / 'capture.log').open('w')
    rec = subprocess.Popen(['ffmpeg', '-v', 'warning', '-f', 'x11grab', '-framerate', '8', '-video_size', '642x562', '-i', ':99+300,160', '-an', '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '24', '-threads', '1', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-y', str(folder / 'simulator-live.mp4')], env=env, stdout=capture, stderr=capture)
    feed = subprocess.run([sys.executable, str(ROOT / 'feed_video.py'), source, '--seconds', '40'], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
    (folder / 'feed.log').write_text(feed.stdout)
    if feed.returncode:
        raise RuntimeError('feeder failed')
    request('/eof', {'end': True})
    deadline = time.monotonic() + 100
    while True:
        s = request('/state')
        if s['status'] in ['stopped', 'error']:
            break
        if time.monotonic() > deadline:
            raise TimeoutError('drain')
        time.sleep(0.5)
    time.sleep(3)
    subprocess.run([sys.executable, str(ROOT / 'capture_native.py'), str(folder / 'native-after.png')], check=True)
    (folder / 'final-state.json').write_text(json.dumps(request('/state'), ensure_ascii=False, indent=2))
    if s['status'] == 'error':
        raise RuntimeError(s)
finally:
    if rec and rec.poll() is None:
        rec.send_signal(signal.SIGINT)
        rec.wait(timeout=10)
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    log.close()
