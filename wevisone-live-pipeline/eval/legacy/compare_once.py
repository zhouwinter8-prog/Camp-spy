"""One authorized 40s live comparison. Does not launch/retry extra experiments."""
import hashlib
import json
from pathlib import Path
import sqlite3
import os
import signal
import statistics
import subprocess
import sys
import time
import urllib.request
import urllib.error
from measure import metrics
BASE = Path(__file__).resolve().parent
URL = 'http://127.0.0.1:18765'
SOURCE = BASE.parent / 'p0-context/context-20261106-224827/input/guangzhou-context.mp4'

def get():
    return json.load(urllib.request.urlopen(URL + '/state', timeout=5))

def post(path, data):
    r = urllib.request.Request(URL + path, data=json.dumps(data, ensure_ascii=False).encode(), headers={'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(r, timeout=5))

def main():
    deadline = time.monotonic() + 210
    while True:
        try:
            s = get()
        except urllib.error.URLError:
            if time.monotonic() > deadline:
                raise TimeoutError('Local bridge startup deadline')
            time.sleep(0.2)
            continue
        if s['status'] == 'error':
            raise RuntimeError(s)
        if s['backend_ready']:
            break
        if time.monotonic() > deadline:
            raise TimeoutError('Model warmup deadline')
        time.sleep(0.2)
    active = json.loads((BASE / 'runtime/active.json').read_text())
    root = Path(active['run_dir'])
    if (root / 'comparison-start.json').exists():
        raise RuntimeError('This comparison has already been started')
    with SOURCE.open('rb') as f:
        source_sha = hashlib.file_digest(f, 'sha256').hexdigest()
    (root / 'comparison-start.json').write_text(json.dumps(dict(source=str(SOURCE), sha256=source_sha, fps=2, duration=40, started_at=time.time(), baseline='20261107-033754', frame_interval_s=1.8), indent=2))
    subprocess.run([sys.executable, str(BASE / 'capture_native.py'), str(root / 'simulator-before.png')], check=True, timeout=10)
    env = {**os.environ, 'DISPLAY': ':99', 'XAUTHORITY': '/tmp/xvfb-run.oYqxCw/Xauthority'}
    capture_log = (root / 'capture.log').open('w')
    capture = subprocess.Popen(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-f', 'x11grab', '-framerate', '8', '-video_size', '642x562', '-i', ':99+300,160', '-t', '150', '-an', '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '24', '-threads', '1', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-y', str(root / 'simulator-live.mp4')], env=env, stderr=capture_log)
    post('/command', {'text': '帮我留意厕所标识和奶茶店'})
    print('MODEL_READY / starting single 40s comparison', flush=True)
    try:
        subprocess.run([sys.executable, str(BASE / 'feed_video.py'), str(SOURCE), '--seconds', '40'], check=True, timeout=65)
        post('/eof', {})
        deadline = min(deadline, time.monotonic() + 110)
        while True:
            s = get()
            if s['status'] == 'error':
                raise RuntimeError(s)
            if s.get('scanner_done') and s['status'] == 'stopped':
                break
            if time.monotonic() > deadline:
                raise TimeoutError('Drain deadline')
            time.sleep(0.2)
        (root / 'final-state.json').write_text(json.dumps(s, ensure_ascii=False, indent=2))
    finally:
        time.sleep(1)
        post('/stop', {})
        capture.send_signal(signal.SIGINT)
        capture.wait(timeout=10)
        capture_log.close()
    db = sqlite3.connect(f"file:{root / 'memory.sqlite'}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    result = metrics(root)
    result['state'] = s
    result['verified'] = [dict(r) for r in db.execute('SELECT * FROM observations WHERE verified=1')]
    result['frames'] = []
    result['gates'] = {}
    for payload, in db.execute("SELECT payload FROM events WHERE type='inference_complete' ORDER BY id"):
        d = json.loads(payload)
        r = d['result']
        g = r.get('gates', {})
        for k, v in g.items():
            if isinstance(v, str):
                result['gates'][k + ':' + v] = result['gates'].get(k + ':' + v, 0) + 1
        result['frames'].append(dict(frame_id=d['frame_id'], source_ts=d['source_ts'], model_s=r['finished_at'] - r['started_at'], latency_s=d['available'] - d['received'], calls=len(r['calls']), ocr=[o['text'] for o in r['observations'] if not o['verified']], gates=g))
    result['median_latency_s'] = statistics.median(result['frame_latency_s'])
    result['tea_hit'] = any((o['kind'] == 'tea' and o['text'] == '奈雪的茶' for o in result['verified']))
    result['restroom_hit'] = any((o['kind'] == 'restroom' for o in result['verified']))
    (root / 'comparison.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    baseline = metrics(BASE / 'runtime/20261107-033754')
    print(json.dumps({'run_dir': str(root), 'baseline_frames': baseline['completed_frames'], 'baseline_median_model_s': baseline['median_model_s'], 'frames': result['completed_frames'], 'median_model_s': result['median_model_s'], 'tea_hit': result['tea_hit'], 'restroom_hit': result['restroom_hit'], 'model_calls': result['model_calls'], 'processed_source_times': result['source_timestamps']}, ensure_ascii=False, indent=2), flush=True)
if __name__ == '__main__':
    main()
