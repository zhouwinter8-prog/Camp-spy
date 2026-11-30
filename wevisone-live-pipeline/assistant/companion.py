"""Local Xiaoci HTTP adapter. No model weights, credentials or shared DB writes."""
import hashlib
import json
import os
import time
import threading
from urllib.request import Request, build_opener, ProxyHandler
from urllib.parse import urlparse


class CompanionClient:
    def __init__(self, url, conversation='wevisone', timeout=20):
        parsed = urlparse(url)
        if parsed.scheme != 'http' or parsed.hostname not in {'127.0.0.1', 'localhost', '::1'} or parsed.path not in {'', '/'} or parsed.query or parsed.fragment or parsed.username:
            raise ValueError('companion URL must be a local HTTP origin')
        if not conversation or len(conversation)>80 or not all(c.isascii() and (c.isalnum() or c in '_-') for c in conversation):
            raise ValueError('invalid companion conversation')
        self.url = url.rstrip('/')
        self.conversation = conversation
        self.timeout = timeout
        self.http = build_opener(ProxyHandler({}))

    def request(self, path, payload=None):
        data = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
        request = Request(self.url + path, data=data, headers={'Content-Type':'application/json'})
        return self.http.open(request, timeout=self.timeout)

    def json(self, path, payload=None):
        with self.request(path, payload) as response:
            return json.loads(response.read(2*1024*1024))

    def chat(self, text, session, execution):
        result = dict(text='', expression='gentle', memorySources=[], visualSources=[], proposals=[])
        started = time.monotonic()
        with self.request('/api/chat', dict(conversation=self.conversation, message=text,
                          channel='wevisone', wevisone=dict(session=session, execution=execution))) as response:
            if 'text/event-stream' not in response.headers.get('Content-Type',''):
                raise ValueError('companion did not return SSE')
            event, lines, total = '', [], 0
            done = False
            while True:
                raw = response.readline(65537)
                if not raw:
                    break
                total += len(raw)
                if len(raw)>65536 or total>2*1024*1024 or time.monotonic()-started>self.timeout:
                    raise TimeoutError('companion response limit')
                line = raw.decode('utf-8').rstrip('\r\n')
                if line.startswith('event:'): event=line[6:].strip()
                elif line.startswith('data:'): lines.append(line[5:].strip())
                elif not line and lines:
                    data = json.loads('\n'.join(lines)); lines=[]
                    if event=='error': raise RuntimeError('companion generation failed')
                    if event=='delta': result['text'] += data.get('text','')
                    if event=='done': result.update(data); done=True
            if not done or not result['text'].strip():
                raise RuntimeError('incomplete companion response')
        return result


def configure(pipeline, url, conversation='wevisone', client=None):
    pipeline.companion = client or CompanionClient(url, conversation)
    pipeline.state['companion'] = dict(enabled=True, status='ready', conversation=conversation, text='')
    pipeline.companion_sync_lock = threading.Lock()


def session_id(pipeline):
    return hashlib.sha256(str(pipeline.memory.session_id).encode()).hexdigest()[:32]


def sync(pipeline):
    with pipeline.companion_sync_lock:
        return _sync(pipeline)


def _sync(pipeline):
    with pipeline.memory.lock:
        day = pipeline.memory.rows('SELECT day FROM sessions WHERE id=?',(pipeline.memory.session_id,))[0]['day']
        rows = pipeline.memory.rows('SELECT * FROM entities WHERE session=?',(pipeline.memory.session_id,))
        observations = [dict(id=row['id'], name=row['canonical_name'], category=row['category'],
                            status=row['status'] if row['status'] in {'verified','disputed'} else 'candidate',
                            day=day, source_ts=row['t_last'], direction=row['direction'], screenshot=row['screenshot']) for row in rows]
    return pipeline.companion.json('/api/wevisone/context', dict(session=session_id(pipeline), observations=observations))


def schedule_sync(pipeline):
    if not getattr(pipeline,'companion',None): return
    # Coalesce visual updates; never wait for network on the verifier thread.
    with pipeline.lock:
        pipeline.companion_sync_dirty = True
        if getattr(pipeline,'companion_sync_running',False): return
        pipeline.companion_sync_running = True
    def work():
        while True:
            with pipeline.lock:
                if not pipeline.companion_sync_dirty:
                    pipeline.companion_sync_running = False
                    return
                pipeline.companion_sync_dirty = False
            try: sync(pipeline)
            except Exception:
                with pipeline.lock:
                    pipeline.state['companion']['sync_error'] = 'sync-failed'
    threading.Thread(target=work,daemon=True).start()


def respond(pipeline, text, request_id, execution, chat_only=False):
    """Network calls run outside pipeline/SQLite locks; late results never replace HUD."""
    from assistant.agent import storage
    try:
        sync(pipeline)
        reply = pipeline.companion.chat(text, session_id(pipeline), execution)
        error = None
    except Exception as exc:
        reply = dict(text='', expression='concerned')
        error = type(exc).__name__
    with pipeline.lock, pipeline.memory.lock:
        if request_id != storage.get(pipeline.memory,'request_id',0):
            return '旧请求已作废'
        pipeline.state['companion'] = dict(reply, enabled=True, request_id=request_id,
                                         status='error' if error else 'ready', error=error,
                                         conversation=pipeline.companion.conversation)
        agent = pipeline.state['agent']
        # Confirmation choices and authoritative task results always stay in front.
        if not error and chat_only and not agent.get('options'):
            full = reply['text'].strip()
            pages = [full[i:i+12] for i in range(0,min(len(full),240),12)]
            agent.update(reply=pages[0], pages=pages, expression=reply.get('expression','gentle'),
                         companion=True)
            pipeline.state.update(reply=pages[0], reply_at=time.time())
            storage.put(pipeline.memory,'view',agent)
            rows=pipeline.memory.rows("SELECT id FROM dialogue WHERE request_id=? AND role='assistant' ORDER BY id DESC LIMIT 1",(request_id,))
            if rows:
                pipeline.memory.db.execute('UPDATE dialogue SET text=? WHERE id=?',(full,rows[0]['id']))
                pipeline.memory.db.commit()
            else:
                storage.say(pipeline.memory,request_id,agent['source'],'assistant',full)
        elif error and chat_only and not agent.get('options'):
            agent.update(reply='小棘暂时无法回应',pages=['小棘暂时无法回应'])
            pipeline.state.update(reply=agent['reply'],reply_at=time.time())
        return pipeline.state['agent'].get('reply', execution['reply'])


def from_environment(pipeline):
    url = os.environ.get('XIAOCI_URL')
    if url:
        configure(pipeline,url,os.environ.get('XIAOCI_CONVERSATION','wevisone'))
