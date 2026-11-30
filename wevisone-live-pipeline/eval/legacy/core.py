"""Bounded value-based frame selection and append-only memory."""
import json
import sqlite3
import threading
import time

class Mailbox:
    """Streaming adjacent-frame segments; every completed segment is scanned."""

    def __init__(self, capacity=96, threshold=0.065, max_span=1.0):
        self.cv = threading.Condition()
        self.frames = []
        self.segment = []
        self.previous = None
        self.capacity = capacity
        self.threshold = threshold
        self.max_span = max_span
        self.closed = False
        self.dropped = 0

    def flush(self):
        if not self.segment:
            return
        best = max(self.segment, key=lambda f: (f.get('sharpness', 0), f['id']))
        best['selection'] = dict(policy='adjacent_segments', selected=dict(frame_id=best['id'], source_ts=best['source_ts']), candidates=[dict(frame_id=f['id'], source_ts=f['source_ts'], sharpness=f.get('sharpness', 0), adjacent_difference=f.get('adjacent_difference', 0)) for f in self.segment])
        self.dropped += len(self.segment) - 1
        self.frames.append(best)
        self.segment = []
        self.cv.notify_all()

    def put(self, frame):
        with self.cv:
            if self.closed or len(self.frames) >= self.capacity:
                return False
            pixels = frame.get('_thumbnail', b'')
            previous = self.previous
            delta = sum((abs(a - b) for a, b in zip(pixels, previous))) / len(pixels) / 255 if pixels and previous else 0.0
            frame['adjacent_difference'] = delta
            if self.segment and (delta >= self.threshold or frame['source_ts'] - self.segment[0]['source_ts'] >= self.max_span):
                self.flush()
            self.segment.append(frame)
            self.previous = pixels
            return True

    def take(self):
        with self.cv:
            self.cv.wait_for(lambda: self.frames or self.closed)
            return self.frames.pop(0) if self.frames else None

    def close(self):
        with self.cv:
            self.flush()
            self.closed = True
            self.cv.notify_all()

    def pending_count(self):
        with self.cv:
            return len(self.frames) + bool(self.segment)

class Ledger:

    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.db.executescript('\n        PRAGMA journal_mode=WAL;\n        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, at REAL, type TEXT, payload TEXT);\n        CREATE TABLE IF NOT EXISTS intents(id INTEGER PRIMARY KEY, kind TEXT, request TEXT, status TEXT, created REAL, updated REAL);\n        CREATE TABLE IF NOT EXISTS observations(id INTEGER PRIMARY KEY, received REAL, available REAL, source_ts REAL, frame_id INTEGER, text TEXT, verified INTEGER, kind TEXT, box TEXT, evidence TEXT);\n        ')
        self.db.commit()

    def event(self, kind, data):
        with self.lock:
            c = self.db.execute('INSERT INTO events(at,type,payload) VALUES(?,?,?)', (time.time(), kind, json.dumps(data, ensure_ascii=False)))
            self.db.commit()
            return c.lastrowid

    def rows(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args)]

    def request(self, text):
        with self.lock:
            self.event('user_input', {'text': text})
            kinds = [k for k, terms in [('restroom', ['厕所', '洗手间', '卫生间']), ('tea', ['奶茶', '茶店'])] if any((t in text for t in terms))]
            if '取消' in text:
                for k in kinds:
                    self.db.execute("UPDATE intents SET status='cancelled',updated=? WHERE kind=? AND status='pending'", (time.time(), k))
                self.db.commit()
                return '已取消指定待办。' if kinds else '请说明要取消哪个待办。'
            if any((t in text for t in ['哪里', '在哪', '叫什么', '刚才', '昨天', '看到什么', '记得'])):
                return self.recall(text, kinds)
            if '没办完' in text or '待办' in text:
                pending = self.pending()
                return '待办：' + ('；'.join((i['request'] for i in pending)) or '暂无')
            if not kinds:
                return '可以让我留意厕所标识或奶茶店，也可以查询刚才看到的目标。'
            for k in kinds:
                if not self.rows("SELECT id FROM intents WHERE kind=? AND status='pending'", (k,)):
                    now = time.time()
                    self.db.execute('INSERT INTO intents(kind,request,status,created,updated) VALUES(?,?,?,?,?)', (k, '留意厕所标识' if k == 'restroom' else '想喝奶茶', 'pending', now, now))
            self.db.commit()
            return '记住了，我会留意。'

    def pending(self):
        return self.rows("SELECT * FROM intents WHERE status='pending'")

    def recall(self, text, kinds, at=None):
        if not kinds and '看到什么' not in text:
            return '没有这类物品的可靠记录。可以查询厕所标识或奶茶店。'
        rows = self.rows('SELECT * FROM observations WHERE verified=1 AND available<=? ORDER BY available DESC', (at if at is not None else time.time(),))
        rows = [o for o in rows if not kinds or o['kind'] in kinds]
        if '昨天' in text:
            import datetime
            yesterday = datetime.datetime.now().astimezone().date() - datetime.timedelta(days=1)
            rows = [o for o in rows if datetime.datetime.fromtimestamp(o['received']).astimezone().date() == yesterday]
        if not rows:
            return '还没有可靠的目标记录。'
        o = rows[0]
        return f"记录中看到“{o['text']}”，视频时间 {o['source_ts']:.1f} 秒。" + ('这是标识，不代表已确认入口。' if o['kind'] == 'restroom' else '看到店铺不代表已经购买。')

    def record(self, frame, result):
        now = time.time()
        alerts = []
        with self.lock:
            for o in result['observations']:
                self.db.execute('INSERT INTO observations(received,available,source_ts,frame_id,text,verified,kind,box,evidence) VALUES(?,?,?,?,?,?,?,?,?)', (frame['received'], now, frame['source_ts'], frame['id'], o['text'], int(o.get('verified', False)), o.get('kind', 'text'), json.dumps(o['box']), json.dumps(o.get('evidence', []), ensure_ascii=False)))
                if o.get('verified'):
                    for intent in self.pending():
                        if intent['kind'] != o.get('kind'):
                            continue
                        prior = self.rows("SELECT at FROM events WHERE type='alert' AND json_extract(payload,'$.intent')=? ORDER BY id DESC LIMIT 1", (intent['id'],))
                        if prior and now - prior[0]['at'] < 15:
                            continue
                        alert = dict(text=f"看到{o['text']}。" + ('已找到标识，入口尚未确认。' if o['kind'] == 'restroom' else '可以留意这家店。'), intent=intent['id'], frame_id=frame['id'], source_ts=frame['source_ts'], created=now)
                        self.event('alert', alert)
                        alerts.append(alert)
                        if o['kind'] == 'restroom':
                            self.db.execute("UPDATE intents SET status='fulfilled',updated=? WHERE id=?", (now, intent['id']))
            self.db.commit()
            self.event('inference_complete', dict(frame_id=frame['id'], source_ts=frame['source_ts'], received=frame['received'], available=now, result=result))
        return alerts
