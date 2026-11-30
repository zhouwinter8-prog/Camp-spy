"""Video ingress -> latest-only inference -> memory -> native glasses HTTP bridge."""
import argparse
import base64
import io
import json
import os
from pathlib import Path
import queue
import signal
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from PIL import Image, ImageFilter, ImageStat
from track_pipeline import Pipeline as TrackPipeline
from hud_state import crop_focus

BASE = Path(__file__).resolve().parent


class ModalBackend:
    def __init__(self, folder):
        python = Path.home()/'.local/share/uv/tools/modal/bin/python'
        self.log = (folder/'modal.log').open('w')
        self.proc = subprocess.Popen([str(python), str(BASE/'modal_worker.py'),str(folder/'modal-app.json')],
                                     cwd=BASE.parent, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=self.log, text=True, bufsize=1)
        self.replies = queue.Queue()
        self.waiters = {}
        self.rpc_lock = threading.Lock()
        self.rpc_id = 0
        self.startup=[]
        def read():
            for line in self.proc.stdout:
                if line.startswith('PIPELINE_JSON '):
                    reply=json.loads(line[len('PIPELINE_JSON '):])
                    if reply.get('startup'):
                        self.startup.append(reply);(folder/'startup.json').write_text(json.dumps(self.startup,ensure_ascii=False,indent=2));continue
                    target=self.waiters.get(reply.get('id'),self.replies)
                    target.put(reply)
                else:
                    self.log.write(line);self.log.flush()
            self.replies.put({'error':'Modal worker exited'})
        threading.Thread(target=read,daemon=True).start()
        try:reply = self.replies.get(timeout=180)
        except queue.Empty:
            self.close()
            raise TimeoutError('Backend startup exceeded 180s; last stages: '+','.join(s['stage'] for s in self.startup)) from None
        if not reply.get('ready'):
            self.close()
            raise RuntimeError(reply)

    def rpc(self, op, **kwargs):
        with self.rpc_lock:
            self.rpc_id+=1
            rid=self.rpc_id
            response=queue.Queue();self.waiters[rid]=response
            self.proc.stdin.write(json.dumps(dict(id=rid,op=op,**kwargs))+'\n')
            self.proc.stdin.flush()
        try:
            reply=response.get(timeout=100)
            if 'error' in reply:raise RuntimeError(reply['error'])
            return reply['result']
        finally:self.waiters.pop(rid,None)

    def scan_many(self,jpegs,seeds=()):return self.rpc('scan_many',jpegs=[base64.b64encode(j).decode() for j in jpegs],seeds=[dict(s,jpeg=base64.b64encode(s['jpeg']).decode()) for s in seeds])
    def understand_batch(self,jobs):return self.rpc('understand_batch',jobs=[dict(j,jpeg=base64.b64encode(j['jpeg']).decode()) for j in jobs])
    def gpu_batch(self,jobs,texts):return self.rpc('gpu_batch',jobs=[dict(j,jpeg=base64.b64encode(j['jpeg']).decode()) for j in jobs],texts=texts)
    def classify(self,texts):return self.rpc('classify',texts=texts)
    def ground(self,jpeg,queries):return self.rpc('ground',jpeg=base64.b64encode(jpeg).decode(),queries=queries)

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=12)
        except (OSError,subprocess.TimeoutExpired):
            self.proc.terminate()
            try:self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(timeout=5)
        self.log.close()


class Pipeline(TrackPipeline):
    def __init__(self,folder,seconds=300,backend=None):
        super().__init__(folder,seconds,backend,ModalBackend)


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,status,body,content='application/json'):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type',content)
        self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):pass

    def do_GET(self):
        path=urlparse(self.path).path;p=self.server.pipeline
        if path=='/state':self.send(200,p.snapshot())
        elif path=='/camera':
            # Read the image and its ingress timestamp atomically, independently of inference.
            with p.lock:
                camera=dict(frame_id=p.state.get('latest_frame',0),
                            source_ts=p.state.get('source_ts'),
                            received=p.state.get('last_received'),
                            png='')
                preview=p.preview
                if hasattr(p,'hud'):camera.update(p.hud(camera['source_ts'] or 0))
            # The Mono resource pool is small; keep video textures bounded.
            if preview:
                image=Image.open(io.BytesIO(preview));image.thumbnail((320,180))
                encoded=io.BytesIO();image.save(encoded,'PNG')
                camera['png']=base64.b64encode(encoded.getvalue()).decode()
            self.send(200,camera)
        elif path=='/evidence':
            with p.lock:
                tasks=p.hud(p.state.get('source_ts',0))['tasks']
                cards=[]
                for task in tasks:
                    if not task['confirmed']:continue
                    records=[r for r in p.hints.records.values() if r['intent_id']==task['id'] and r['outcome']=='confirmed']
                    record=max(records,key=lambda r:r.get('resolved_at',r['created']))
                    tid=record['track_id']
                    rows=p.memory.rows("SELECT id,payload FROM understandings WHERE track_id=? AND status='verified' ORDER BY id DESC LIMIT 1",(tid,))
                    if not rows:continue
                    view=json.loads(rows[0]['payload'])['view'];crop=Path(view['frame_path'])
                    if crop.exists():cards.append(dict(task,track_id=tid,crop=str(crop),source_ts=view['source_ts'],focus_box=crop_focus(view),evidence_id=f"{tid}:{rows[0]['id']}"))
            for card in cards:
                image=Image.open(card.pop('crop')).convert('RGB');image.thumbnail((144,80));out=io.BytesIO();image.save(out,'PNG');card['png']=base64.b64encode(out.getvalue()).decode()
            self.send(200,dict(cards=cards))
        elif path=='/frame.png':
            self.send(200 if p.preview else 204,p.preview,'image/png')
        elif path=='/':self.send(200,(BASE/'console.html').read_bytes(),'text/html; charset=utf-8')
        elif path=='/source.mp4' and self.server.source:
            # Browser uploads and the CLI feeder are alternative sources. File is read only.
            size=self.server.source.stat().st_size;start=0;end=size-1
            header=self.headers.get('Range')
            if header:
                import re
                m=re.fullmatch(r'bytes=(\d+)-(\d*)',header)
                if not m:return self.send(416,{'error':'invalid range'})
                start=int(m[1]);end=min(end,int(m[2])) if m[2] else end
                if start>end:return self.send(416,{'error':'invalid range'})
            self.send_response(206 if header else 200)
            self.send_header('Content-Type','video/mp4');self.send_header('Accept-Ranges','bytes')
            self.send_header('Content-Length',str(end-start+1))
            if header:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
            self.end_headers()
            try:
                with self.server.source.open('rb') as f:
                    f.seek(start);remaining=end-start+1
                    while remaining:
                        block=f.read(min(65536,remaining))
                        if not block:break
                        self.wfile.write(block);remaining-=len(block)
            except (BrokenPipeError,ConnectionResetError):pass
        else:self.send(404,{'error':'not found'})

    def do_POST(self):
        # Only same-origin browser requests or native/CLI clients; prevent cross-site local writes.
        origin=self.headers.get('Origin')
        if origin and origin not in [f'http://{self.headers.get("Host")}']:
            return self.send(403,{'error':'origin rejected'})
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=2_000_000:return self.send(413,{'error':'body size'})
            body=self.rfile.read(size);path=urlparse(self.path).path;p=self.server.pipeline
            if path=='/frame':
                fid=p.submit(body,float(self.headers.get('X-Source-Time','0')))
                self.send(202,{'frame_id':fid})
            elif path=='/command':
                d=json.loads(body);text=d['text']
                if not isinstance(text,str) or not 0<len(text)<=500:raise ValueError('invalid text')
                self.send(200,{'reply':p.command(text)})
            elif path=='/displayed':
                d=json.loads(body);p.displayed(d);self.send(200,{'ok':True})
            elif path=='/camera-displayed':
                d=json.loads(body);p.memory.event('camera_displayed',d);self.send(200,{'ok':True})
            elif path=='/eof':p.mailbox.close();self.send(200,{'ok':True})
            elif path=='/stop':p.stop();self.send(200,{'ok':True})
            else:self.send(404,{'error':'not found'})
        except (ValueError,KeyError,OSError) as exc:self.send(400,{'error':str(exc)})


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=18765)
    parser.add_argument('--seconds',type=int,default=300)
    parser.add_argument('--source',type=Path)
    parser.add_argument('--run-dir',type=Path,default=BASE/'runtime'/time.strftime('%Y%m%d-%H%M%S'))
    args=parser.parse_args()
    if not 10<=args.seconds<=300:parser.error('session duration must be 10..300 seconds')
    p=Pipeline(args.run_dir,args.seconds)
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    server.pipeline=p;server.source=args.source
    worker=threading.Thread(target=p.work,daemon=True);worker.start()
    threading.Timer(args.seconds,p.stop).start()
    (BASE/'runtime'/'active.json').write_text(json.dumps({'run_dir':str(args.run_dir),'port':args.port,'pid':os.getpid()}))
    print(f'Phone bridge http://127.0.0.1:{args.port} | run {args.run_dir}',flush=True)
    def terminate(signum, frame):
        p.stop()
        threading.Thread(target=server.shutdown,daemon=True).start()
    signal.signal(signal.SIGTERM,terminate)
    try:server.serve_forever(poll_interval=.5)
    except KeyboardInterrupt:pass
    finally:
        p.stop();worker.join(timeout=100);server.server_close()


if __name__=='__main__':main()
