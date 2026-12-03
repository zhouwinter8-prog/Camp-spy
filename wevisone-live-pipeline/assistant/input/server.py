"""Video ingress -> latest-only inference -> memory -> native glasses HTTP bridge."""
import argparse
import base64
import io
import json
import os
import sys
from pathlib import Path
import queue
import signal
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from PIL import Image
from assistant.pipeline import Pipeline as TrackPipeline
from assistant.display.hud import crop_focus
from assistant.config import ROOT as BASE, CONFIG
from assistant.input.voice import voice_input

class ModalBackend:

    def __init__(self, folder):
        python = Path.home() / '.local/share/uv/tools/modal/bin/python'
        python = os.environ.get('MODAL_PYTHON') or (str(python) if python.exists() else sys.executable)
        self.log = (folder / 'modal.log').open('w')
        self.proc = subprocess.Popen([str(python), '-m', 'assistant.cloud.modal_worker', str(folder / 'modal-app.json')], cwd=BASE, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, text=True, bufsize=1)
        self.replies = queue.Queue()
        self.waiters = {}
        self.rpc_lock = threading.Lock()
        self.rpc_id = 0
        self.startup = []

        def read():
            for line in self.proc.stdout:
                if line.startswith('PIPELINE_JSON '):
                    reply = json.loads(line[len('PIPELINE_JSON '):])
                    if reply.get('startup'):
                        self.startup.append(reply)
                        (folder / 'startup.json').write_text(json.dumps(self.startup, ensure_ascii=False, indent=2))
                        continue
                    target = self.waiters.get(reply.get('id'), self.replies)
                    target.put(reply)
                else:
                    self.log.write(line)
                    self.log.flush()
            self.replies.put({'error': 'Modal worker exited'})
        threading.Thread(target=read, daemon=True).start()
        try:
            reply = self.replies.get(timeout=CONFIG['budget']['startup_timeout_s'])
        except queue.Empty:
            self.close()
            raise TimeoutError('Backend startup exceeded 180s; last stages: ' + ','.join((s['stage'] for s in self.startup))) from None
        if not reply.get('ready'):
            self.close()
            raise RuntimeError(reply)

    def rpc(self, op, on_progress=None, **kwargs):
        with self.rpc_lock:
            self.rpc_id += 1
            rid = self.rpc_id
            response = queue.Queue()
            self.waiters[rid] = response
            self.proc.stdin.write(json.dumps(dict(id=rid, op=op, **kwargs)) + '\n')
            self.proc.stdin.flush()
        try:
            while True:
                reply = response.get(timeout=CONFIG['budget']['rpc_timeout_s'])
                if 'error' in reply:
                    raise RuntimeError(reply['error'])
                if reply.get('progress'):
                    if on_progress:on_progress(reply['result'])
                    continue
                return reply['result']
        finally:
            self.waiters.pop(rid, None)

    def scan_many(self, jpegs, seeds=()):
        return self.rpc('scan_many', jpegs=[base64.b64encode(j).decode() for j in jpegs], seeds=[dict(s, jpeg=base64.b64encode(s['jpeg']).decode()) for s in seeds])

    def track(self,jpeg,seeds=()):
        return self.rpc('track',jpeg=base64.b64encode(jpeg).decode(),seeds=[dict(s,jpeg=base64.b64encode(s['jpeg']).decode()) for s in seeds])

    def track_sequence(self,frames,seeds=()):
        return self.rpc('track_sequence',frames=[dict(f,jpeg=base64.b64encode(f['jpeg']).decode()) for f in frames],seeds=[dict(s,jpeg=base64.b64encode(s['jpeg']).decode()) for s in seeds])

    def understand_batch(self, jobs):
        return self.rpc('understand_batch', jobs=[dict(j, jpeg=base64.b64encode(j['jpeg']).decode()) for j in jobs])

    def gpu_batch(self, jobs, texts):
        return self.rpc('gpu_batch', jobs=[dict(j, jpeg=base64.b64encode(j['jpeg']).decode()) for j in jobs], texts=texts)

    def classify(self, texts):
        return self.rpc('classify', texts=texts)

    def dialogue(self, payload):
        return self.rpc("dialogue", payload=payload)

    def ground(self, jpeg, queries, regions=None, targets=None, on_candidate=None):
        return self.rpc('ground_stream' if on_candidate else 'ground', on_progress=on_candidate,jpeg=base64.b64encode(jpeg).decode(), queries=queries, regions=regions, targets=targets)

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=12)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
        self.log.close()

class Pipeline(TrackPipeline):

    def __init__(self, folder, seconds=300, backend=None, category_memory_path=None, session_id=None):
        super().__init__(folder, seconds, backend, ModalBackend, category_memory_path=category_memory_path,session_id=session_id)
        self.playback_scale = float(os.environ.get('PIPELINE_SLOWDOWN', CONFIG['input']['slowdown']))

class Handler(BaseHTTPRequestHandler):

    def log_message(self, *args):
        pass

    def send(self, status, body, content='application/json'):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', content)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        path = urlparse(self.path).path
        p = self.server.pipeline
        if path == '/vision/events':
            with p.vision_requests.cv:
                return self.send(200,list(p.vision_requests.events))
        if path == '/vision/state':
            return self.send(200,p.vision_requests.snapshot())
        if path in ('/','/companion'):
            return self.send(200,(BASE / 'assistant/display/companion.html').read_bytes(),'text/html; charset=utf-8')
        if path == '/state':
            voice_input(p)
            self.send(200, p.snapshot())
        elif path == '/pose/state':
            self.send(200,p.snapshot().get('pose',dict(enabled=False)))
        elif path == '/pose/preview':
            service=getattr(p,'pose_service',None)
            self.send(200,service.preview() if service else dict(png='',pose=dict(enabled=False)))
        elif path == '/companion/memory/proposals':
            from urllib.parse import urlencode
            if not getattr(p,'companion',None): return self.send(409,{'error':'companion-disabled'})
            try:
                self.send(200,p.companion.json('/api/memory-agent/proposals?'+urlencode({'conversation':p.companion.conversation})))
            except Exception:
                self.send(502,{'error':'companion-unavailable'})
        elif path in ('/camera','/camera-review'):
            with p.lock:
                max_camera_age=8.0 if path=='/camera-review' else CONFIG['decision']['hud_max_age_s']
                def preview_hud(ts):
                    if path!='/camera-review':return p.hud(ts)
                    from assistant.display.hud import overlay_state
                    result=overlay_state(p.entity_table,p.precise_results,p.hints.records_view(),p.memory.rows('SELECT * FROM intents'),ts,max_age=max_camera_age,decision_source_ts=p.state.get('source_ts',ts))
                    if p.state.get('mode')!='vision':result['highlights']=[]
                    return result
                camera = dict(frame_id=p.state.get('latest_frame', 0), source_ts=p.state.get('source_ts'), received=p.state.get('last_received'), png='')
                preview = p.preview
                # Compose a recent analyzed image with its own coordinates.
                # Reading the latest ingress preview while OCR is still running
                # otherwise hides every box at normal asynchronous latency.
                scanned=next((f for f in reversed(p.ocr_cache) if f.get('mode_generation',0)==p.mode_generation),None) if preview else None
                # CPU object projection can finish ahead of dense-page OCR.
                # Prefer its newer verified position/image rather than waiting
                # for that independent OCR stream to catch up.
                projected=sorted((t['views'][-1] for t in p.entity_table.values() if t.get('views') and (t.get('ground_verified') or t.get('ground_candidate'))),key=lambda v:v['source_ts'],reverse=True)
                for view in projected if preview else []:
                    if (0<=p.state.get('source_ts',0)-view['source_ts']<=max_camera_age
                            and (not scanned or view['source_ts']>scanned['source_ts'] or not preview_hud(scanned['source_ts'])['highlights'])
                            and preview_hud(view['source_ts'])['highlights']):
                        scanned=dict(view,received=p.state.get('last_received'))
                        break
                if scanned and 0<=p.state.get('source_ts',0)-scanned['source_ts']<=max_camera_age:
                    camera.update({k:scanned.get(k) for k in ('frame_id','source_ts','received')})
                    image=Image.open(scanned['original_path']).convert('RGB')
                    image.thumbnail((320,180))
                    canvas=Image.new('RGB',(320,180))
                    canvas.paste(image,((320-image.width)//2,(180-image.height)//2))
                    encoded=io.BytesIO();canvas.save(encoded,'PNG');preview=encoded.getvalue()
                if hasattr(p, 'hud'):
                    camera.update(preview_hud(camera['source_ts'] or 0))
                    camera.update(review=path=='/camera-review',delay_s=max(0,p.state.get('source_ts',0)-(camera['source_ts'] or 0)))
            if preview:
                image = Image.open(io.BytesIO(preview))
                image.thumbnail((320, 180))
                encoded = io.BytesIO()
                image.save(encoded, 'PNG')
                camera['png'] = base64.b64encode(encoded.getvalue()).decode()
            self.send(200, camera)
        elif path == '/evidence':
            with p.lock:
                tasks = p.hud(p.state.get('source_ts', 0))['tasks']
                cards = []
                for task in tasks:
                    if not task['confirmed']:
                        continue
                    records = [r for r in p.hints.records.values() if r['intent_id'] == task['id'] and r['outcome'] == 'confirmed']
                    record = max(records, key=lambda r: r.get('resolved_at', r['created']))
                    tid = record['track_id']
                    rows = p.memory.rows("SELECT id,payload FROM understandings WHERE track_id=? AND status='verified' ORDER BY id DESC LIMIT 1", (tid,))
                    if not rows:
                        continue
                    view = json.loads(rows[0]['payload'])['view']
                    crop = Path(view['frame_path'])
                    if crop.exists():
                        cards.append(dict(task, track_id=tid, crop=str(crop), source_ts=view['source_ts'], focus_box=crop_focus(view), evidence_id=f"{tid}:{rows[0]['id']}"))
            for card in cards:
                image = Image.open(card.pop('crop')).convert('RGB')
                image.thumbnail((144, 80))
                out = io.BytesIO()
                image.save(out, 'PNG')
                card['png'] = base64.b64encode(out.getvalue()).decode()
            self.send(200, dict(cards=cards))
        elif path == '/frame.png':
            self.send(200 if p.preview else 204, p.preview, 'image/png')
        elif path == '/':
            self.send(200, Path(__file__).with_name('console.html').read_bytes(), 'text/html; charset=utf-8')
        elif path == '/source.mp4' and self.server.source:
            size = self.server.source.stat().st_size
            start = 0
            end = size - 1
            header = self.headers.get('Range')
            if header:
                import re
                m = re.fullmatch('bytes=(\\d+)-(\\d*)', header)
                if not m:
                    return self.send(416, {'error': 'invalid range'})
                start = int(m[1])
                end = min(end, int(m[2])) if m[2] else end
                if start > end:
                    return self.send(416, {'error': 'invalid range'})
            self.send_response(206 if header else 200)
            self.send_header('Content-Type', 'video/mp4')
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Content-Length', str(end - start + 1))
            if header:
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.end_headers()
            try:
                with self.server.source.open('rb') as f:
                    f.seek(start)
                    remaining = end - start + 1
                    while remaining:
                        block = f.read(min(65536, remaining))
                        if not block:
                            break
                        self.wfile.write(block)
                        remaining -= len(block)
            except (BrokenPipeError, ConnectionResetError):
                pass
        else:
            self.send(404, {'error': 'not found'})

    def do_POST(self):
        origin = self.headers.get('Origin')
        if origin and origin not in [f"http://{self.headers.get('Host')}"]:
            return self.send(403, {'error': 'origin rejected'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            route = urlparse(self.path).path
            if route in ('/voice', '/voice/start') and self.server.pipeline.state.get('mode') == 'off':
                return self.send(409, {'error':'voice-disabled'})
            if route == '/frame' and self.server.pipeline.state.get('mode','vision') != 'vision':
                return self.send(409, {'error':'vision-disabled'})
            if urlparse(self.path).path == '/voice/start' and size == 0:
                return self.send(200, voice_input(self.server.pipeline).start())
            if urlparse(self.path).path == '/voice' and size == 0:
                return self.send(200, voice_input(self.server.pipeline).transcribe(b''))
            if not 0 < size <= 2000000:
                return self.send(413, {'error': 'body size'})
            body = self.rfile.read(size)
            path = urlparse(self.path).path
            p = self.server.pipeline
            if path in ('/vision/request','/vision/cancel'):
                if path=='/vision/cancel': return self.send(200,p.vision_requests.cancel())
                if p.state.get('mode')!='vision': return self.send(409,{'error':'vision-disabled'})
                return self.send(202,p.vision_requests.submit(json.loads(body)))
            if path in ('/pose/observations','/pose/target','/pose/ack','/pose/reset'):
                service=getattr(p,'pose_service',None)
                if service is None:return self.send(409,{'error':'pose-disabled'})
                d=json.loads(body)
                if path in ('/pose/reset','/pose/target'): p.vision_requests.cancel()
                if path=='/pose/reset':
                    with p.lock:service.reset()
                    return self.send(200,{'ok':True,'revision':service.revision})
                if path=='/pose/observations':return self.send(200,service.external(d))
                if path=='/pose/target':
                    service.select(d['point']);return self.send(200,{'ok':True})
                return self.send(200,service.acknowledge(d['incident_id'],d['response']))
            if path == '/voice/start':
                return self.send(200, voice_input(p).start())
            if path == '/voice':
                return self.send(200, voice_input(p).transcribe(body))
            if path == '/mode':
                d = json.loads(body)
                return self.send(200, p.set_mode(d['mode']))
            if path == '/frame':
                revision=self.headers.get('X-Pose-Revision')
                if revision is not None and (not getattr(p,'pose_service',None) or int(revision)!=p.pose_service.revision):
                    return self.send(409,{'error':'pose input session changed'})
                timestamp=float(self.headers.get('X-Source-Time', '0'))
                fid = p.submit(body,timestamp,pose_revision=int(revision)) if revision is not None else p.submit(body,timestamp)
                self.send(202, {'frame_id': fid})
            elif path in ('/companion/memory/confirm','/companion/memory/feedback','/companion/memory/search'):
                if not getattr(p,'companion',None): return self.send(409,{'error':'companion-disabled'})
                try:
                    self.send(200,p.companion.json('/api/memory-agent/'+path.rsplit('/',1)[-1],json.loads(body)))
                except Exception:
                    self.send(502,{'error':'companion-memory-request-failed'})
            elif path == '/companion/chat':
                d=json.loads(body)
                voice_input(p).invalidate()
                reply=p.companion_chat(d['text'],d.get('source','text'))
                self.send(200,{'reply':reply,'agent':p.state['agent'],'companion':p.state['companion']})
            elif path == '/command':
                d = json.loads(body)
                text = d['text']
                if not isinstance(text, str) or not 0 < len(text) <= 500:
                    raise ValueError('invalid text')
                source = d.get('source', 'text')
                if source == 'navigation':
                    expected = d.get('request_id')
                    if type(expected) is not int or expected < 0:
                        raise ValueError('navigation requires an integer request_id')
                    from assistant.agent import storage
                    if expected != storage.get(p.memory, 'request_id', 0):
                        return self.send(409, {'error':'request superseded'})
                    voice_input(p).invalidate()
                    reply = p.command(text, 'text', expected_request=expected)
                else:
                    voice_input(p).invalidate()
                    reply = p.command(text, source)
                self.send(200, {'reply': reply, 'agent': p.state.get('agent', {})})
            elif path == '/displayed':
                d = json.loads(body)
                p.displayed(d)
                self.send(200, {'ok': True})
            elif path == '/camera-displayed':
                d = json.loads(body)
                p.memory.event('camera_displayed', d)
                self.send(200, {'ok': True})
            elif path == '/eof':
                p.mailbox.close()
                self.send(200, {'ok': True})
            elif path == '/stop':
                p.stop()
                self.send(200, {'ok': True})
            else:
                self.send(404, {'error': 'not found'})
        except (ValueError, KeyError, TypeError, OSError) as exc:
            self.send(409 if str(exc) == 'request superseded' else 400, {'error': str(exc)})

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=CONFIG['input']['port'])
    parser.add_argument('--seconds', type=int, default=CONFIG['budget']['wall_limit_s'])
    parser.add_argument('--source', type=Path)
    parser.add_argument('--mode', choices=['off','voice','vision'], default='vision')
    parser.add_argument('--run-dir', type=Path, default=BASE / 'runtime' / time.strftime('%Y%m%d-%H%M%S'))
    parser.add_argument('--category-memory', type=Path, default=BASE / 'runtime' / 'category-memory.sqlite')
    parser.add_argument('--companion-url', default=os.environ.get('XIAOCI_URL'))
    parser.add_argument('--companion-conversation', default=os.environ.get('XIAOCI_CONVERSATION','wevisone'))
    parser.add_argument('--companion-only', action='store_true', help='Local companion without starting the visual/Modal backend')
    parser.add_argument('--session-id', help='Session identity within the persistent run directory')
    parser.add_argument('--pose-backend', choices=['off','rtmpose','external'], default='off')
    parser.add_argument('--pose-model-dir', type=Path)
    parser.add_argument('--pose-only', action='store_true', help='Pose camera pipeline without starting Modal/OCR')
    parser.add_argument('--continuous-local', action='store_true', help='Keep a local-only companion/pose session running until stopped')
    args = parser.parse_args()
    if not 10 <= args.seconds <= CONFIG['budget']['wall_limit_s']:
        parser.error('session duration must be 10..300 seconds')
    if args.companion_only and (not args.companion_url or args.mode=='vision'):
        parser.error('--companion-only requires --companion-url and --mode voice or off')
    if args.pose_only and (args.pose_backend=='off' or args.mode!='vision' or args.companion_only):
        parser.error('--pose-only requires an enabled pose backend, --mode vision and no --companion-only')
    if args.continuous_local and not (args.pose_only or args.companion_only):
        parser.error('--continuous-local is only allowed without the Modal visual backend')
    (BASE / 'runtime').mkdir(parents=True,exist_ok=True)
    p = Pipeline(args.run_dir, args.seconds, category_memory_path=args.category_memory,session_id=args.session_id)
    if args.companion_url:
        from assistant.companion import configure
        configure(p,args.companion_url,args.companion_conversation)
    p.state['input_source'] = 'demo' if args.source else 'live'
    p.set_mode(args.mode)
    p.companion_only=args.companion_only or (args.pose_only and bool(args.companion_url))
    p.pose_only=args.pose_only
    if args.continuous_local:p.state['deadline']=None
    if args.pose_backend!='off':
        from assistant.perception.pose_service import configure_pose
        configure_pose(p,args.pose_backend,args.pose_model_dir)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.pipeline = p
    server.source = args.source
    worker = threading.Thread(target=p.work, daemon=True)
    if args.pose_only:
        p.state.update(status='pose',description='RTMPose姿态观察；未连接机器人动作接口')
    elif args.companion_only:
        p.state.update(status='companion',description='小棘陪伴；视觉与任务执行未启用')
    else:
        worker.start()
    if not args.continuous_local:threading.Timer(args.seconds, p.stop).start()
    (BASE / 'runtime' / 'active.json').write_text(json.dumps({'run_dir': str(args.run_dir), 'port': args.port, 'pid': os.getpid()}))
    print(f'Phone bridge http://127.0.0.1:{args.port} | run {args.run_dir}', flush=True)

    def terminate(signum, frame):
        p.stop()
        threading.Thread(target=server.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, terminate)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        p.stop()
        if worker.ident is not None: worker.join(timeout=CONFIG['budget']['rpc_timeout_s'])
        server.server_close()
if __name__ == '__main__':
    main()
