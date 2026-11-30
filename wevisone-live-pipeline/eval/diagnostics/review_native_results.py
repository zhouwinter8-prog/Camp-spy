"""Read-only native review of actual live model output; never runs inference."""
import base64
import io
import json
import sqlite3
import time
import sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.display.hud import crop_focus
folder = ROOT / 'runtime/native-tasks/live'
db = sqlite3.connect(f'file:{folder}/memory.sqlite?mode=ro', uri=True, check_same_thread=False)
db.row_factory = sqlite3.Row
state = json.loads((folder / 'final-state.json').read_text())
state.update(status='结果回看 · 模型输出待核对', alert=None, reply='', last_received=0)
items = []

def png(path, bounds):
    im = Image.open(path).convert('RGB')
    im.thumbnail(bounds)
    out = io.BytesIO()
    im.save(out, 'PNG')
    return base64.b64encode(out.getvalue()).decode()
for row in db.execute("SELECT at,payload FROM events WHERE type='two_stage_alert' ORDER BY id"):
    alert = json.loads(row['payload'])
    if alert['stage'] != 'confirm':
        continue
    tid = alert['track_ids'][0]
    raw = db.execute("SELECT payload FROM understandings WHERE track_id=? AND status='verified' AND available<=? ORDER BY available DESC LIMIT 1", (tid, row['at'])).fetchone()
    if not raw:
        continue
    view = json.loads(raw['payload'])['view']
    frame = folder / 'frames' / f"{view['frame_id']:05d}.jpg"
    items.append(dict(alert=alert, view=view, frame_png=png(frame, (320, 180)), crop_png=png(view['frame_path'], (144, 80)), focus_box=crop_focus(view)))
if not items:
    raise RuntimeError('no actual confirmations to review')
(folder / 'review-manifest.json').write_text(json.dumps([dict(alert=i['alert'], view=i['view'], focus_box=i['focus_box']) for i in items], ensure_ascii=False, indent=2))
start = time.monotonic()

class H(BaseHTTPRequestHandler):

    def log_message(self, *a):
        pass

    def do_GET(self):
        index = int((time.monotonic() - start) / 6) % len(items)
        item = items[index]
        a = item['alert']
        v = item['view']
        if self.path == '/camera':
            d = dict(frame_id=v['frame_id'], source_ts=v['source_ts'], received=a['created'], mode='review', png=item['frame_png'], highlights=[dict(track_id=a['track_ids'][0], box=v['box'], stage='confirm', label='模型输出 ' + a['canonical_name'])])
        if self.path == '/camera':
            d['review_card'] = dict(name=a['canonical_name'], source_ts=v['source_ts'], evidence_id=a['alert_id'], png=item['crop_png'], focus_box=item['focus_box'])
        elif self.path == '/evidence':
            d = dict(cards=[dict(name=a['canonical_name'], source_ts=v['source_ts'], evidence_id=a['alert_id'], png=item['crop_png'], focus_box=item['focus_box'])])
        elif self.path not in ['/camera', '/evidence']:
            d = state
        raw = json.dumps(d, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length', 0)))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{}')
ThreadingHTTPServer(('127.0.0.1', 18765), H).serve_forever()
