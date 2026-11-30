"""Isolated HUD rehearsal; no imports from or writes to the live pipeline."""
import argparse
import base64
import io
import json
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from PIL import Image
TRACK = {'yoshinoya': [[0, 82, 72, 50, 144], [1, 82, 72, 52, 148], [2, 82, 56, 52, 164], [3, 56, 58, 54, 176], [4, 12, 72, 54, 154], [5, -30, 72, 54, 150]], 'nayuki': [[14, 50, 122, 66, 64], [15, 34, 112, 74, 72], [16, 4, 92, 84, 74], [17, -8, 80, 80, 86]], 'toilet': [[14, 336, 112, 44, 30], [15, 350, 90, 48, 32], [16, 364, 74, 54, 34], [17, 396, 40, 54, 40], [18, 446, 0, 56, 42]]}

def box(track, t):
    keys = TRACK[track]
    a = b = keys[0]
    for key in keys[1:]:
        b = key
        if t <= b[0]:
            break
        a = key
    f = max(0, min(1, (t - a[0]) / max(0.001, b[0] - a[0])))
    x, y, w, h = [a[i] + (b[i] - a[i]) * f for i in range(1, 5)]
    return [1.125 * x + 120, 1.125 * y, 1.125 * (x + w) + 120, 1.125 * (y + h)]

class Script:

    def __init__(self, video):
        self.video = video
        self.start = time.monotonic()
        self.fixed = 0
        self.waiting = True
        self.review = False
        self.paused = False
        self.cache = {}
        self.lock = threading.RLock()
        self.alert_created = time.time()
        self.reply = ''
        self.reply_at = 0
        self.revision = 0
        self.phase = 'waiting'
        self.camera_received = time.time()
        self.camera_acks = []
        self.display_acks = []
        self.state_served = False

    def snapshot(self):
        t = self.fixed if self.fixed is not None else max(0, min(18.999, time.monotonic() - self.start - 2))
        waiting = self.waiting and (self.fixed is not None or time.monotonic() - self.start < 2)
        now = time.time()
        tasks = [dict(id=i, label=label, status='寻找中', confirmed=False) for i, label in enumerate(['吉野家', '奶茶店', '厕所'])]
        highlights = []
        for i, track, label, begin, confirm, end in [(0, 'yoshinoya', '吉野家', 0.8, 2.4, 4), (1, 'nayuki', '奈雪的茶', 14, 14.8, 16.2), (2, 'toilet', '厕所', 14, 16.2, 17.6)]:
            if t >= confirm:
                tasks[i].update(status='已找到', confirmed=True, name=label, source_ts=11 + confirm)
            elif t >= begin:
                tasks[i]['status'] = '待确认'
            if begin <= t < end:
                highlights.append(dict(track_id=track, label=label, box=box(track, t), source_ts=t + 11, stage='confirm' if t >= confirm else 'hint', age_s=0))
        alert = None
        if t >= 16.2:
            alert = dict(alert_id='mock-toilet', text='厕所 · 往右上方吊牌走', created=now - max(0, t - 16.2))
        return (dict(status='waiting' if waiting else 'watching', source_ts=t + 11, last_received=now - 5 if self.paused else now, tasks=tasks, highlights=highlights, verification_queue=int(1.6 <= t < 2.4 or 14 <= t < 14.8), alert=alert, reply=self.reply, reply_at=self.reply_at, latest_frame=self.revision * 1000 + int(t * 10) + 1, playback_scale=1), t, waiting)

    def prepare(self, t):
        key = round(t, 3)
        if key not in self.cache:
            result = subprocess.run(['ffmpeg', '-v', 'error', '-threads', '1', '-ss', str(11 + key), '-i', str(self.video), '-frames:v', '1', '-vf', 'scale=320:180', '-threads', '1', '-f', 'image2pipe', '-vcodec', 'png', 'pipe:1'], check=True, capture_output=True, timeout=30)
            with Image.open(io.BytesIO(result.stdout)) as im:
                if im.size != (320, 180):
                    raise ValueError('unexpected preview size')
            self.cache[key] = base64.b64encode(result.stdout).decode()

    def camera(self):
        with self.lock:
            state, t, waiting = self.snapshot()
            key = round(t, 3)
            review = self.review
            png = '' if waiting else self.cache.get(key, '')
        if not waiting and (not png):
            self.prepare(t)
            with self.lock:
                png = self.cache[key]
        return dict(frame_id=state['latest_frame'], source_ts=state['source_ts'], received=self.camera_received, png=png, highlights=state['highlights'], mode='review' if review else 'live')

class Handler(BaseHTTPRequestHandler):

    def log_message(self, *args):
        pass

    def output(self, code, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        try:
            if self.path == '/camera':
                self.output(200, self.server.script.camera())
            elif self.path == '/state':
                with self.server.script.lock:
                    self.server.script.state_served = True
                    result = self.server.script.snapshot()[0]
                self.output(200, result)
            elif self.path == '/dev/status':
                with self.server.script.lock:
                    s = self.server.script
                    state, _, _ = s.snapshot()
                    result = dict(phase=s.phase, revision=s.revision, state_served=s.state_served, state=state, camera_acks=list(s.camera_acks), display_acks=list(s.display_acks))
                self.output(200, result)
            else:
                self.output(404, dict(error='not found'))
        except Exception as e:
            self.output(500, dict(error=str(e)))

    def do_POST(self):
        n = int(self.headers.get('Content-Length', 0))
        if n > 65536:
            return self.output(413, {})
        try:
            body = json.loads(self.rfile.read(n) or b'{}')
        except ValueError:
            return self.output(400, {})
        s = self.server.script
        if self.path == '/dev/control' and (not body.get('waiting', False)):
            try:
                s.prepare(float(body['t']))
            except Exception as e:
                return self.output(500, dict(error=str(e)))
        with s.lock:
            if self.path in ('/camera-displayed', '/displayed'):
                (s.camera_acks if self.path == '/camera-displayed' else s.display_acks).append(body)
                print(json.dumps(dict(route=self.path, body=body, received_at=time.time()), ensure_ascii=False), flush=True)
                self.output(200, dict(ok=True))
            elif self.path == '/command':
                s.reply = '收到：' + str(body.get('text', ''))
                s.reply_at = time.time()
                self.output(200, dict(ok=True, reply=s.reply))
            elif self.path == '/dev/control':
                s.fixed = body.get('t', 0)
                s.revision += 1
                s.phase = body.get('phase', 'unnamed')
                s.camera_received = time.time()
                s.state_served = False
                s.waiting = body.get('waiting', False)
                s.review = body.get('review', False)
                s.paused = body.get('paused', False)
                self.output(200, dict(ok=True, revision=s.revision, frame_id=s.snapshot()[0]['latest_frame']))
            else:
                self.output(404, {})

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--video', type=Path, default=Path.home() / 'wevisone-modal/p0-context/context-20261106-224827/input/guangzhou-context.mp4')
    args = p.parse_args()
    if not args.video.is_file():
        p.error('video does not exist: ' + str(args.video))
    server = ThreadingHTTPServer(('127.0.0.1', 18766), Handler)
    server.script = Script(args.video)
    print('HUD mock listening on 127.0.0.1:18766', flush=True)
    server.serve_forever()
if __name__ == '__main__':
    main()
