import base64
import io
import threading
import time
import unittest
from PIL import Image
from assistant.vision_requests import VisionRequests, validate_result

RESULT=dict(status='ok',description='前方有步道',candidate_id=None,needs_confirmation=False)
def frame(n=1):
    out=io.BytesIO(); Image.new('RGB',(32,32)).save(out,'JPEG')
    return dict(frame_id=n,captured_at=time.time(),image_base64=base64.b64encode(out.getvalue()).decode())

class VisionTests(unittest.TestCase):
    def wait(self,predicate):
        end=time.time()+2
        while time.time()<end:
            if predicate(): return
            time.sleep(.005)
        self.fail('worker did not settle')
    def make(self,provider,**kw):
        s=VisionRequests(provider,**kw); self.addCleanup(s.close); return s
    def test_latest_only(self):
        entered=threading.Event(); release=threading.Event(); calls=[]; self.addCleanup(release.set)
        def provider(job,timeout):
            calls.append(job['frame_id']); entered.set(); release.wait(1); return RESULT
        s=self.make(provider); s.submit(frame()); self.assertTrue(entered.wait(1))
        s.submit(frame(2)); s.submit(frame(3)); release.set()
        self.wait(lambda:s.snapshot()['status']=='done'); self.assertEqual(calls,[1,3])
        self.assertNotIn('jpeg',str(s.events)); self.assertNotIn(RESULT['description'],str(s.events))
    def test_inflight_cancel(self):
        entered=threading.Event(); release=threading.Event(); self.addCleanup(release.set)
        def provider(*_): entered.set(); release.wait(1); return RESULT
        s=self.make(provider); s.submit(frame()); entered.wait(1); s.cancel(); release.set()
        self.wait(lambda:bool(s.events)); self.assertEqual(s.snapshot()['status'],'cancelled')
    def test_target_change(self):
        context=[0]; s=self.make(lambda *_:RESULT,context=lambda:context[0]); s.submit(frame())
        self.wait(lambda:s.snapshot()['status']=='done'); context[0]=1
        self.assertEqual(s.snapshot()['status'],'expired')
    def test_bad_format(self):
        s=self.make(lambda *_:'not json'); s.submit(frame()); self.wait(lambda:s.snapshot()['status']=='error')
        self.assertNotIn('result',s.snapshot())
    def test_timeout_keeps_single_call(self):
        entered=threading.Event(); release=threading.Event(); self.addCleanup(release.set); calls=[]
        def provider(*_): calls.append(1); entered.set(); release.wait(1); return RESULT
        s=self.make(provider,timeout=.02); s.submit(frame()); entered.wait(1); time.sleep(.03)
        self.assertEqual(s.snapshot()['status'],'timeout'); s.submit(frame(2)); time.sleep(.03)
        self.assertEqual(len(calls),1); release.set(); self.wait(lambda:len(s.events)==2)
    def test_reject_stale_and_bad_candidate(self):
        s=self.make(lambda *_:RESULT); d=frame(); d['captured_at']-=30
        with self.assertRaises(ValueError): s.submit(d)
        with self.assertRaises(ValueError): validate_result(dict(RESULT,candidate_id='stranger'),dict(task_type='select_person',candidates=[dict(id='a')]))
    def test_expired_completion(self):
        s=self.make(lambda *_:(time.sleep(.04) or RESULT),max_age=.02); s.submit(frame())
        self.wait(lambda:s.snapshot()['status']=='expired')
    def test_provider_failure_redacted(self):
        def provider(*_): raise RuntimeError('secret-key')
        s=self.make(provider); s.submit(frame()); self.wait(lambda:s.snapshot()['status']=='error')
        self.assertNotIn('secret-key',str(s.snapshot())+str(s.events))

    def test_http_request_cancel_remains_responsive(self):
        import json
        import urllib.request
        from http.server import ThreadingHTTPServer
        from types import SimpleNamespace
        from assistant.input.server import Handler
        entered=threading.Event(); release=threading.Event(); self.addCleanup(release.set)
        def provider(*_): entered.set(); release.wait(1); return RESULT
        service=self.make(provider)
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        server.pipeline=SimpleNamespace(state=dict(mode='vision'),vision_requests=service)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        url='http://127.0.0.1:'+str(server.server_port)
        def post(path,data):
            request=urllib.request.Request(url+path,json.dumps(data).encode(),{'Content-Type':'application/json'})
            with urllib.request.urlopen(request,timeout=.5) as response:return json.load(response)
        self.assertEqual(post('/vision/request',frame())['status'],'queued')
        self.assertTrue(entered.wait(.5))
        self.assertEqual(post('/vision/cancel',{})['status'],'cancelled')
        release.set(); self.wait(lambda:bool(service.events))
        with urllib.request.urlopen(url+'/vision/state') as response:
            self.assertEqual(json.load(response)['status'],'cancelled')

    def test_openai_compatible_transport(self):
        import json
        import os
        from unittest.mock import patch
        from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
        from assistant.vision_requests import OpenAICompatibleVision
        received=[]
        class Model(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                received.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                body=json.dumps(dict(choices=[dict(message=dict(content=json.dumps(RESULT)))])).encode()
                self.send_response(200); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
        server=ThreadingHTTPServer(('127.0.0.1',0),Model)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        with patch.dict(os.environ,{'SHANYOU_VLM_URL':f'http://127.0.0.1:{server.server_port}/v1/chat/completions','SHANYOU_VLM_MODEL':'test'}):
            s=self.make(OpenAICompatibleVision()); s.submit(frame()); self.wait(lambda:s.snapshot()['status']=='done')
        self.assertEqual(received[0]['model'],'test')
        self.assertTrue(received[0]['messages'][1]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,'))
