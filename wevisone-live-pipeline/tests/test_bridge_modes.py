"""Real HTTP handler/worker integration with deterministic local model and ASR ports."""
import http.client
import io
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from PIL import Image
from assistant.pipeline import Pipeline
from assistant.input.server import Handler
from assistant.input.voice import VoiceInput


def wait_until(predicate):
    deadline=time.monotonic()+3
    while not predicate():
        if time.monotonic()>deadline:raise AssertionError('worker condition timed out')
        time.sleep(.01)


class Backend:
    def __init__(self):
        self.scans=0;self.gpus=0;self.dialogues=0
        self.scan_error=False;self.block_scan=False;self.block_gpu=False;self.block_dialogue=False
        self.entered=threading.Event();self.release=threading.Event()
        self.rows=[]
    def close(self):pass
    def scan_many(self,jpegs,seeds=()):
        self.scans+=1
        if self.block_scan:self.entered.set();self.release.wait(3)
        if self.scan_error:raise TimeoutError('old visual RPC failed')
        return [dict(texts=self.rows,objects=[]) for _ in jpegs]
    def gpu_batch(self,jobs,texts):
        self.gpus+=1
        if self.block_gpu:self.entered.set();self.release.wait(3)
        return dict(results=[],coarse_results=[dict(text=t,category='奶茶店',confidence=.9) for t in texts],calls=[],gpu_seconds=.01)
    def dialogue(self,payload):
        self.dialogues+=1
        if self.block_dialogue:self.entered.set();self.release.wait(3)
        return dict(raw=json.dumps(dict(analysis=dict(type='task',referents=['咖啡店'],ambiguous=False,conflict=False,confidence=.9),actions=[dict(op='add_task',target='咖啡店')])),gpu_seconds=.01)


class BridgeModeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.backend=Backend()
        self.p=Pipeline(Path(self.temp.name),30,backend=self.backend)
        self.worker=threading.Thread(target=self.p.work);self.worker.start()
        wait_until(lambda:getattr(self.p,'verifier_running',False))
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);self.server.pipeline=self.p;self.server.source=None
        self.http_thread=threading.Thread(target=self.server.serve_forever);self.http_thread.start()
        self.asr_calls=[]
        class ASR:
            def warmup(inner):self.asr_calls.append('warmup');return {}
            def transcribe(inner,pcm):self.asr_calls.append('transcribe');return dict(text='测试指令',audio_s=.3,error=None)
        self.p.voice_input=VoiceInput(self.p,ASR())
        b=io.BytesIO();Image.effect_noise((960,540),80).convert('RGB').save(b,'JPEG');self.jpeg=b.getvalue()
    def tearDown(self):
        self.backend.release.set();self.p.stop();self.worker.join(4)
        self.server.shutdown();self.server.server_close();self.http_thread.join(2)
        self.assertFalse(self.worker.is_alive());self.p.memory.close();self.temp.cleanup()
    def request(self,method,path,data=None,headers=None):
        conn=http.client.HTTPConnection(*self.server.server_address,timeout=5)
        body=json.dumps(data).encode() if isinstance(data,dict) else data
        conn.request(method,path,body,headers or {});r=conn.getresponse();raw=r.read();status=r.status;conn.close()
        return status,json.loads(raw) if raw else None
    def mode(self,value):
        code,state=self.request('POST','/mode',dict(mode=value));self.assertEqual(code,200);return state
    def test_http_schema_modes_navigation_and_hud_model(self):
        code,state=self.request('GET','/state');self.assertEqual(code,200)
        self.assertEqual(state['agent']['mode'],'vision');self.assertEqual(state['voice']['state'],'idle');self.assertEqual(state['input_source'],'live');self.assertTrue(state['bridge_session'])
        for invalid in ['invalid',{},None,1]:self.assertEqual(self.request('POST','/mode',dict(mode=invalid))[0],400)
        states=[]
        for mode in ['off','voice','vision']:
            state=self.mode(mode);states.append(state);self.assertEqual(state['mode'],mode);self.assertEqual(state['agent']['mode'],mode)
            if mode!='vision':
                self.assertEqual(self.request('POST','/frame',self.jpeg)[0],409)
                self.assertEqual(self.request('GET','/camera')[1]['png'],'')
                review=self.request('GET','/camera-review')[1]
                self.assertEqual(review['png'],'')
                self.assertFalse(review['highlights'])
                self.assertFalse(state['highlights'])
        self.mode('off');self.assertEqual(self.request('POST','/voice/start',{})[0],409)
        self.assertEqual(self.request('POST','/voice',struct.pack('<h',2000)*4800)[0],409);self.assertFalse(self.asr_calls)
        code,result=self.request('POST','/command',dict(text='任意文字',source='text'));self.assertEqual(code,200)
        self.assertEqual(result['agent']['mode'],'off');rid=result['agent']['request_id']
        self.assertEqual(self.request('POST','/command',dict(text='确认',source='navigation',request_id=rid-1))[0],409)
        self.assertEqual(self.request('POST','/command',dict(text='确认',source='navigation',request_id=rid))[0],200)
        # Load the actual HUD model against states fetched from actual HTTP routes.
        script="const M=require('./assistant/display/glasses/src/hud/model');const states=JSON.parse(process.argv[1]);for(const s of states){const m=M.model(s);if(m.mode!==s.mode)throw Error('mode mismatch');}console.log('PASS real HTTP states -> HUD model');"
        r=subprocess.run(['node','-e',script,json.dumps(states)],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertIn('PASS',r.stdout)
    def test_voice_mode_dialogue_and_resume_visual(self):
        self.mode('voice');self.assertEqual(self.request('POST','/voice/start',{})[0],200)
        code,result=self.request('POST','/voice',struct.pack('<h',2000)*4800)
        self.assertEqual(code,200);self.assertIsNone(result['error']);self.assertEqual(self.backend.dialogues,1)
        self.assertEqual(self.p.state['agent']['mode'],'voice');self.assertEqual(self.p.state['agent']['source'],'voice')
        self.assertEqual(self.backend.scans,0);self.assertEqual(self.backend.gpus,0)
        self.mode('vision');self.assertEqual(self.request('POST','/frame',self.jpeg)[0],202)
        wait_until(lambda:self.p.state['scanned']==1)

    def test_camera_displays_recent_analyzed_frame_with_matching_box(self):
        self.p.memory.add_intent(dict(kind='按名称查找',rule=dict(canonical_contains='青禾饭庄'),queries=[]),'找青禾饭庄吃饭')
        self.backend.rows=[dict(text='青禾饭庄',confidence=.99,box=[400,220,550,310])]
        self.request('POST','/frame',self.jpeg,{'X-Source-Time':'0'})
        wait_until(lambda:self.p.state['scanned']==1)
        # Ingress moves on while the next OCR is still being processed.
        self.backend.block_scan=True
        self.request('POST','/frame',self.jpeg,{'X-Source-Time':'0.5'})
        self.assertTrue(self.backend.entered.wait(2))
        code,camera=self.request('GET','/camera')
        self.assertEqual(code,200)
        self.assertEqual(camera['frame_id'],1)
        self.assertEqual(camera['source_ts'],0)
        self.assertTrue(camera['highlights'])
        self.assertEqual(camera['highlights'][0]['source_ts'],camera['source_ts'])
        self.assertEqual(camera['highlights'][0]['stage'],'confirm')
    def test_pending_frames_cleared_and_inflight_ocr_discarded(self):
        self.backend.block_scan=True
        self.request('POST','/frame',self.jpeg);self.assertTrue(self.backend.entered.wait(2))
        self.request('POST','/frame',self.jpeg)
        state=self.mode('voice');self.assertIn(state['visual_inflight'],(1,2));self.assertEqual(state['buffered_frames'],0)
        self.backend.release.set();wait_until(lambda:self.p.state['visual_inflight']==0)
        self.assertEqual(self.p.state['scanned'],0);self.assertIn(self.backend.scans,(1,2))
        self.assertFalse(self.p.memory.rows('SELECT * FROM entities'))
        self.assertTrue(self.p.memory.rows("SELECT * FROM events WHERE type='visual_result_discarded'"))
    def test_inflight_gpu_discarded_across_off_and_resume(self):
        self.p.agent.add('奶茶店')
        self.backend.rows=[dict(text='测试茶饮',confidence=.99,box=[400,220,550,310])]
        self.backend.block_gpu=True
        self.request('POST','/frame',self.jpeg);self.assertTrue(self.backend.entered.wait(2))
        self.mode('off');self.mode('vision');self.backend.release.set()
        wait_until(lambda:bool(self.p.memory.rows("SELECT * FROM events WHERE type='visual_result_discarded'")))
        self.assertFalse(self.p.alerts)
        self.assertFalse(self.p.memory.rows("SELECT * FROM entities WHERE status='verified'"))
        self.request('POST','/frame',self.jpeg);wait_until(lambda:self.backend.gpus==2)
        wait_until(lambda:bool(self.p.memory.rows('SELECT * FROM entities')))
    def test_mode_cancels_inflight_voice_without_mutating_tasks(self):
        self.mode('voice');self.backend.block_dialogue=True;result=[]
        thread=threading.Thread(target=lambda:result.append(self.request('POST','/voice',struct.pack('<h',2000)*4800)))
        thread.start();self.assertTrue(self.backend.entered.wait(2));self.mode('off');self.backend.release.set();thread.join(3)
        self.assertFalse(thread.is_alive());self.assertFalse(self.p.agent.tasks());self.assertEqual(result[0][1]['error'],'voice-stale-request')
        self.assertEqual(self.p.state['voice']['state'],'idle')
    def test_same_mode_retry_keeps_recording(self):
        self.mode('voice');self.request('POST','/voice/start',{})
        self.assertEqual(self.mode('voice')['voice']['state'],'recording')

    def test_old_visual_failure_does_not_kill_voice_mode(self):
        self.backend.block_scan=True;self.backend.scan_error=True
        self.request('POST','/frame',self.jpeg);self.assertTrue(self.backend.entered.wait(2))
        self.mode('voice');self.backend.release.set()
        wait_until(lambda:bool(self.p.memory.rows("SELECT * FROM events WHERE type='visual_result_discarded'")))
        self.assertTrue(self.worker.is_alive());self.assertNotEqual(self.p.state['status'],'error')
        self.assertEqual(self.request('POST','/command',dict(text='新的文字指令'))[0],200)

    def test_stale_navigation_does_not_cancel_recording(self):
        self.mode('voice');self.request('POST','/voice/start',{})
        self.assertEqual(self.request('POST','/command',dict(text='旧选项',source='navigation',request_id=99))[0],409)
        self.assertEqual(self.p.state['voice']['state'],'recording')
