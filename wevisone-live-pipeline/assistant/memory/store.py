"""Unified per-user memory, adapted from agent-v1/memory.py (read-only source).
Ports: raw/verified separation, nearby identity merge, profile history, tasks,
session dates and evidence links. Adds tracks and immutable available-time versions.
"""
from contextlib import contextmanager
import datetime
import json
import sqlite3
import threading
import time
from pathlib import Path
from assistant.perception.tracking import iou, text_similarity
from assistant.intents.matching import entity_matches, TAXONOMY

class UnifiedMemory:

    def __init__(self, path, session_id='live', day=None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self._batch_depth = 0
        self.session_id = session_id
        self.db.executescript('\n   PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;\n   CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,day TEXT,kind TEXT,started REAL,ended REAL);\n   CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,at REAL,type TEXT,payload TEXT);\n   CREATE TABLE IF NOT EXISTS tracks(track_id TEXT,session TEXT,kind TEXT,t_first REAL,t_last REAL,status TEXT,understanding TEXT,best_view TEXT,texts TEXT,first_readable REAL,available REAL,PRIMARY KEY(session,track_id));\n   CREATE TABLE IF NOT EXISTS track_views(id INTEGER PRIMARY KEY,session TEXT,track_id TEXT,source_ts REAL,available REAL,frame_id INTEGER,box TEXT,text TEXT,confidence REAL,sharpness REAL,quality REAL,frame_path TEXT,reflection INTEGER DEFAULT 0);\n   CREATE UNIQUE INDEX IF NOT EXISTS view_once ON track_views(session,track_id,frame_id);\n   CREATE TABLE IF NOT EXISTS entities(id INTEGER PRIMARY KEY,session TEXT,canonical_name TEXT,category TEXT,t_first REAL,t_last REAL,track_ids TEXT,screenshot TEXT,box TEXT,confidence REAL,status TEXT,direction TEXT,available REAL);\n   CREATE TABLE IF NOT EXISTS entity_versions(id INTEGER PRIMARY KEY,entity_id INTEGER,available REAL,payload TEXT);\n   CREATE TABLE IF NOT EXISTS understandings(id INTEGER PRIMARY KEY,session TEXT,track_id TEXT,available REAL,status TEXT,entity_id INTEGER,payload TEXT);\n   CREATE TABLE IF NOT EXISTS episodes(id INTEGER PRIMARY KEY,session TEXT,t_first REAL,t_last REAL,summary TEXT,entity_ids TEXT,available REAL);\n   CREATE TABLE IF NOT EXISTS intents(id INTEGER PRIMARY KEY,kind TEXT,request TEXT,rule TEXT,queries TEXT,status TEXT,created REAL,updated REAL,fulfilled_at REAL,entity_id INTEGER,session TEXT);\n   CREATE TABLE IF NOT EXISTS intent_history(id INTEGER PRIMARY KEY,intent_id INTEGER,at REAL,payload TEXT);\n   CREATE TABLE IF NOT EXISTS profile(key TEXT PRIMARY KEY,value TEXT,available REAL,session TEXT);\n   CREATE TABLE IF NOT EXISTS profile_history(id INTEGER PRIMARY KEY,key TEXT,value TEXT,available REAL,session TEXT,source TEXT);\n   CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY,intent_id INTEGER,entity_id INTEGER,created REAL,payload TEXT,UNIQUE(intent_id,entity_id));\n   CREATE TABLE IF NOT EXISTS dialogue(id INTEGER PRIMARY KEY,session TEXT,at REAL,role TEXT,text TEXT,evidence TEXT);\n  ')
        self.db.execute('INSERT OR IGNORE INTO sessions(id,day,kind,started) VALUES(?,?,?,?)', (session_id, day or datetime.date.today().isoformat(), 'video', time.time()))
        self.commit()

    def commit(self):
        if not self._batch_depth:
            self.db.commit()

    @contextmanager
    def batch(self):
        """Persist one causally applied frame atomically instead of fsync per row."""
        with self.lock:
            self._batch_depth += 1
            try:
                yield
            except BaseException:
                self._batch_depth -= 1
                if not self._batch_depth:self.db.rollback()
                raise
            else:
                self._batch_depth -= 1
                self.commit()

    def rows(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args)]

    def event(self, kind, payload, at=None):
        with self.lock:
            self.db.execute('INSERT INTO events(at,type,payload) VALUES(?,?,?)', (time.time() if at is None else at, kind, json.dumps(payload, ensure_ascii=False)))
            self.commit()

    def save_track(self, track, available=None):
        available = time.time() if available is None else available
        with self.lock:
            old = self.rows('SELECT understanding FROM tracks WHERE session=? AND track_id=?', (self.session_id, track['track_id']))
            understanding = old[0]['understanding'] if old else 'ununderstood'
            self.db.execute('INSERT INTO tracks VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(session,track_id) DO UPDATE SET t_last=excluded.t_last,status=excluded.status,best_view=excluded.best_view,texts=excluded.texts,first_readable=excluded.first_readable,available=excluded.available', (track['track_id'], self.session_id, track['kind'], track['t_first'], track['t_last'], track['status'], understanding, json.dumps(track['best_view']), json.dumps(track['texts'], ensure_ascii=False), track['first_readable'], available))
            for v in track['views'][-1:]:
                self.db.execute('INSERT OR IGNORE INTO track_views(session,track_id,source_ts,available,frame_id,box,text,confidence,sharpness,quality,frame_path,reflection) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)', (self.session_id, track['track_id'], v['source_ts'], available, v['frame_id'], json.dumps(v['box']), v.get('text', ''), v['confidence'], v['sharpness'], v['quality'], v['frame_path'], int(v.get('reflection', False))))
            if understanding == 'verified':
                for entity in self.rows('SELECT e.* FROM entities e,json_each(e.track_ids) m WHERE e.session=? AND m.value=?', (self.session_id, track['track_id'])):
                    self.db.execute('UPDATE entities SET t_last=?,available=? WHERE id=?', (max(entity['t_last'], track['t_last']), available, entity['id']))
                    updated = self.rows('SELECT * FROM entities WHERE id=?', (entity['id'],))[0]
                    self.db.execute('INSERT INTO entity_versions(entity_id,available,payload) VALUES(?,?,?)', (entity['id'], available, json.dumps(updated, ensure_ascii=False)))
            self.commit()

    def record_understanding(self, track, result, view, available=None):
        at = time.time() if available is None else available
        e = result['entity']
        eid = None
        with self.lock:
            if e.get('canonical_name') and not e.get('reflection'):
                candidates = self.rows('SELECT * FROM entities WHERE session=? AND canonical_name=? AND category=? AND t_last>=?', (self.session_id, e['canonical_name'], e['category'], track['t_first'] - 10))
                same_track = self.rows('SELECT e.* FROM entities e,json_each(e.track_ids) m WHERE e.session=? AND m.value=? ORDER BY e.id', (self.session_id, track['track_id']))
                if not same_track and track.get('entity_id') and track['entity_id'] != track['track_id']:
                    same_track = self.rows('SELECT e.* FROM entities e,json_each(e.track_ids) m WHERE e.session=? AND m.value=? ORDER BY e.id', (self.session_id, track['entity_id']))
                nearby = self.rows('SELECT * FROM entities WHERE session=? AND t_last>=?', (self.session_id,track['t_first']-5))
                similar = [c for c in nearby if text_similarity(c['canonical_name'],e['canonical_name']) >= .85 and c['category'] in (e['category'],'未知') and self.near(json.loads(c['box']),view['box'],view.get('original_size',(960,540)))]
                old = same_track[0] if same_track else next((c for c in candidates+similar if self.near(json.loads(c['box']),view['box'],view.get('original_size',(960,540)))), None)
                if old and old['status'] == 'disputed':
                    e = dict(e, status='uncertain')
                    result = dict(result, entity=e)
                    self.event('disputed_update_rejected', dict(track_id=track['track_id'],entity_id=old['id']), at)
                    return None
                if old:
                    eid = old['id']
                    members = list(dict.fromkeys(json.loads(old['track_ids']) + [track['track_id']]))
                    self.db.execute('UPDATE entities SET t_first=?,t_last=?,track_ids=?,screenshot=?,box=?,confidence=?,direction=?,available=? WHERE id=?', (min(old['t_first'], track['t_first']), max(old['t_last'], track['t_last']), json.dumps(members), view['frame_path'], json.dumps(view['box']), max(old['confidence'], e['confidence']), e.get('direction', '未知'), at, eid))
                else:
                    cur = self.db.execute('INSERT INTO entities(session,canonical_name,category,t_first,t_last,track_ids,screenshot,box,confidence,status,direction,available) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)', (self.session_id, e['canonical_name'], e['category'], track['t_first'], track['t_last'], json.dumps([track['track_id']]), view['frame_path'], json.dumps(view['box']), e['confidence'], e['status'], e.get('direction', '未知'), at))
                    eid = cur.lastrowid
                self.db.execute('UPDATE entities SET canonical_name=?,category=?,status=? WHERE id=?',(e['canonical_name'],e['category'] if e['category']!='未知' else (old['category'] if old else '未知'),e['status'],eid))
                entity = self.rows('SELECT * FROM entities WHERE id=?', (eid,))[0]
                self.db.execute('INSERT INTO entity_versions(entity_id,available,payload) VALUES(?,?,?)', (eid, at, json.dumps(entity, ensure_ascii=False)))
            self.db.execute('INSERT INTO understandings(session,track_id,available,status,entity_id,payload) VALUES(?,?,?,?,?,?)', (self.session_id, track['track_id'], at, e['status'], eid, json.dumps(dict(result=result, view=view), ensure_ascii=False)))
            self.db.execute('UPDATE tracks SET understanding=? WHERE session=? AND track_id=?', ('reflection' if e.get('reflection') else e['status'], self.session_id, track['track_id']))
            self.commit()
            self.event('understanding_recorded', dict(track_id=track['track_id'], entity_id=eid, status=e['status'], reflection=e.get('reflection', False), evidence=e['evidence']), at)
            return self.rows('SELECT * FROM entities WHERE id=?', (eid,))[0] if eid else None

    def dispute(self, track_ids):
        with self.lock:
            for e in self.rows("SELECT * FROM entities WHERE session=? AND status='verified'", (self.session_id,)):
                if not set(json.loads(e['track_ids'])).intersection(track_ids):
                    continue
                at = time.time()
                self.db.execute("UPDATE entities SET status='disputed',available=? WHERE id=?", (at, e['id']))
                updated = self.rows('SELECT * FROM entities WHERE id=?', (e['id'],))[0]
                self.db.execute('INSERT INTO entity_versions(entity_id,available,payload) VALUES(?,?,?)', (e['id'], at, json.dumps(updated, ensure_ascii=False)))
                for i in self.rows("SELECT id FROM intents WHERE entity_id=? AND status='fulfilled'", (e['id'],)):
                    self.db.execute("UPDATE intents SET status='pending',entity_id=NULL,fulfilled_at=NULL,updated=? WHERE id=?", (at, i['id']))
                    self.intent_version(i['id'], at)
            self.commit()

    @staticmethod
    def near(a, b, size=(960,540)):
        return iou(a, b) > 0.02 or (abs((a[0] + a[2] - b[0] - b[2]) / 2) < size[0]*180/960 and abs((a[1] + a[3] - b[1] - b[3]) / 2) < size[1]*120/540)

    def entities_as_of(self, at, day=None):
        rows = self.rows('SELECT v.payload FROM entity_versions v WHERE v.available<=? AND v.id=(SELECT MAX(v2.id) FROM entity_versions v2 WHERE v2.entity_id=v.entity_id AND v2.available<=?)', (at, at))
        entities = [json.loads(r['payload']) for r in rows if json.loads(r['payload']).get('status') == 'verified']
        if day:
            sessions = {s['id'] for s in self.rows('SELECT id FROM sessions WHERE day=?', (day,))}
            entities = [e for e in entities if e['session'] in sessions]
        return entities

    def observations_as_of(self,at,day=None):
        rows=self.rows('SELECT v.payload FROM entity_versions v WHERE v.available<=? AND v.id=(SELECT MAX(v2.id) FROM entity_versions v2 WHERE v2.entity_id=v.entity_id AND v2.available<=?)',(at,at))
        observations=[json.loads(r['payload']) for r in rows]
        if day:
            sessions={s['id'] for s in self.rows('SELECT id FROM sessions WHERE day=?',(day,))}
            observations=[e for e in observations if e['session'] in sessions]
        # Raw observations remain discoverable, without claiming an identity.
        represented={(e['session'],tid) for e in observations for tid in json.loads(e['track_ids'])}
        raw=self.rows('SELECT v.*,s.day,t.kind FROM track_views v JOIN sessions s ON s.id=v.session JOIN tracks t ON t.session=v.session AND t.track_id=v.track_id WHERE v.available<=? AND v.id=(SELECT MAX(v2.id) FROM track_views v2 WHERE v2.session=v.session AND v2.track_id=v.track_id AND v2.available<=?)',(at,at))
        for v in raw:
            if (v['session'],v['track_id']) in represented or (day and v['day']!=day):continue
            observations.append(dict(id='raw:'+v['session']+':'+v['track_id'],session=v['session'],canonical_name=v['text'] or '未识别物品',category='未知',status='raw',t_first=v['source_ts'],t_last=v['source_ts'],track_ids=json.dumps([v['track_id']]),screenshot=v['frame_path'],box=v['box'],confidence=v['confidence'],direction='未知',available=v['available']))
        return observations

    def pending(self, at=None):
        if at is None:
            return self.rows("SELECT * FROM intents WHERE status='pending'" + (" AND paused=0 ORDER BY priority DESC,id" if any(r["name"] == "paused" for r in self.rows("PRAGMA table_info(intents)")) else ""))
        history = self.rows('SELECT payload FROM intent_history h WHERE at<=? AND id=(SELECT MAX(id) FROM intent_history h2 WHERE h2.intent_id=h.intent_id AND h2.at<=?)', (at, at))
        return [i for r in history if (i := json.loads(r['payload']))['status'] == 'pending']

    def add_intent(self, compiled, request, at=None):
        at = time.time() if at is None else at
        with self.lock:
            existing = self.rows("SELECT id FROM intents WHERE status='pending' AND kind=? AND request=?", (compiled['kind'], request))
            if existing:
                return existing[0]['id']
            cur = self.db.execute('INSERT INTO intents(kind,request,rule,queries,status,created,updated,session) VALUES(?,?,?,?,?,?,?,?)', (compiled['kind'], request, json.dumps(compiled['rule'], ensure_ascii=False), json.dumps(compiled['queries']), 'pending', at, at, self.session_id))
            iid = cur.lastrowid
            self.commit()
            self.intent_version(iid, at)
            return iid

    def intent_version(self, iid, at):
        payload = self.rows('SELECT * FROM intents WHERE id=?', (iid,))[0]
        self.db.execute('INSERT INTO intent_history(intent_id,at,payload) VALUES(?,?,?)', (iid, at, json.dumps(payload, ensure_ascii=False)))
        self.commit()

    def alert_once(self, intent, entity, source_ts, at=None, historical=False):
        at = time.time() if at is None else at
        current = self.rows('SELECT status FROM entities WHERE id=?', (entity['id'],))
        if entity.get('status') != 'verified' or not current or current[0]['status'] != 'verified':
            return None
        payload = dict(text=('看到' + entity['canonical_name'] + '。')[:12], intent=intent['id'], entity_id=entity['id'], track_ids=json.loads(entity['track_ids']), source_ts=source_ts, created=at, canonical_name=entity['canonical_name'], category=entity['category'])
        payload['historical']=historical
        if historical:payload.update(text=('刚才看到'+entity['canonical_name'])[:12],track_ids=[])
        spec=TAXONOMY.get(entity['category'],{})
        payload['text']=payload['text'][:12]
        with self.lock:
            cur = self.db.execute('INSERT OR IGNORE INTO alerts(intent_id,entity_id,created,payload) VALUES(?,?,?,?)', (intent['id'], entity['id'], at, json.dumps(payload, ensure_ascii=False)))
            if not cur.rowcount:
                return None
            if spec.get('fulfill_on_sighting',True):
                self.db.execute("UPDATE intents SET status='fulfilled',updated=?,fulfilled_at=?,entity_id=? WHERE id=?", (at, at, entity['id'], intent['id']))
                self.intent_version(intent['id'], at)
            self.commit()
            self.event('alert', payload, at)
            return payload

    def cancel(self, iid, at=None):
        at = time.time() if at is None else at
        with self.lock:
            self.db.execute("UPDATE intents SET status='cancelled',updated=? WHERE id=? AND status='pending'", (at, iid))
            self.commit()
            self.intent_version(iid, at)

    def set_profile(self, key, value, source='user', at=None):
        at = time.time() if at is None else at
        with self.lock:
            self.db.execute('INSERT INTO profile_history(key,value,available,session,source) VALUES(?,?,?,?,?)', (key, value, at, self.session_id, source))
            self.db.execute('INSERT INTO profile VALUES(?,?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,available=excluded.available,session=excluded.session', (key, value, at, self.session_id))
            self.commit()
            self.event('profile_updated', dict(key=key, value=value), at)

    def profile_as_of(self, key, at, day=None):
        sql = 'SELECT h.* FROM profile_history h JOIN sessions s ON s.id=h.session WHERE key=? AND available<=?'
        args = [key, at]
        if day:
            sql += ' AND s.day=?'
            args.append(day)
        sql += ' ORDER BY available DESC LIMIT 1'
        rows = self.rows(sql, args)
        return rows[0] if rows else None

    def create_episode(self, at=None):
        at = time.time() if at is None else at
        entities = [e for e in self.entities_as_of(at) if e['session'] == self.session_id]
        if not entities:
            return
        with self.lock:
            self.db.execute('INSERT INTO episodes(session,t_first,t_last,summary,entity_ids,available) VALUES(?,?,?,?,?,?)', (self.session_id, min((e['t_first'] for e in entities)), max((e['t_last'] for e in entities)), '看到：' + '、'.join(dict.fromkeys((e['canonical_name'] for e in entities))), json.dumps([e['id'] for e in entities]), at))
            self.commit()

    def lazy_candidates(self, at, limit=4):
        return self.rows("SELECT v.*,t.kind FROM track_views v JOIN tracks t ON t.session=v.session AND t.track_id=v.track_id WHERE v.available<=? AND t.understanding IN ('ununderstood','uncertain') AND v.id=(SELECT id FROM track_views v2 WHERE v2.session=v.session AND v2.track_id=v.track_id AND v2.available<=? ORDER BY quality DESC LIMIT 1) ORDER BY v.quality DESC LIMIT ?", (at, at, limit))

    def query(self, question, rule=None, as_of=None, lazy=None):
        requested = time.time()
        cutoff = requested if as_of is None else as_of
        day = self.rows('SELECT day FROM sessions WHERE id=?', (self.session_id,))[0]['day']
        if '昨天' in question:
            day = (datetime.date.fromisoformat(day) - datetime.timedelta(days=1)).isoformat()
        entities = self.entities_as_of(cutoff, day)
        match = lambda e: not rule or entity_matches(e, rule)
        matches = [e for e in entities if match(e)]
        if not matches and lazy and (as_of is None):
            candidates = self.lazy_candidates(cutoff)
            if candidates:
                self.event('lazy_requested', dict(requested_at=requested, source_cutoff=cutoff, track_ids=[c['track_id'] for c in candidates]))
                lazy(candidates)
                cutoff = time.time()
                matches = [e for e in self.entities_as_of(cutoff, day) if match(e)]
        evidence = [dict(entity_id=e['id'], canonical_name=e['canonical_name'], category=e['category'], first=e['t_first'], last=e['t_last'], screenshot=e['screenshot'], box=json.loads(e['box']), available=e['available']) for e in matches]
        if '喝什么' in question:
            profile = self.profile_as_of('drink_wish', cutoff, day)
            answer = '你说过“' + profile['value'] + '”。' if profile else '该日期没有饮品偏好记录。'
            evidence = [profile] if profile else []
        elif '待办' in question or '没办完' in question:
            answer = '待办：' + ('；'.join((i['request'] for i in self.pending(cutoff))) or '暂无')
        else:
            answer = '；'.join((f"{e['canonical_name']}，视频 {e['t_first']:.1f}–{e['t_last']:.1f} 秒，截图 {e['screenshot']}" for e in matches)) or '该日期没有可靠的匹配记录。'
        self.event('memory_query', dict(question=question, requested_at=requested, as_of=cutoff, historical=as_of is not None, evidence=evidence))
        return dict(answer=answer, evidence=evidence, as_of=cutoff)

    def export(self):
        return {table: self.rows('SELECT * FROM ' + table) for table in ['sessions', 'tracks', 'track_views', 'entities', 'entity_versions', 'understandings', 'episodes', 'intents', 'intent_history', 'profile', 'profile_history', 'alerts', 'events']}

    def close(self):
        with self.lock:
            self.commit()
            self.db.close()
