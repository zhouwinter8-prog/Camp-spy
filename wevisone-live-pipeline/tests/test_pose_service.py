import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from assistant.pipeline import Pipeline
from assistant.input.server import Handler
from assistant.perception.pose_service import configure_pose,PoseService
from tests.test_posture import person
from http.server import ThreadingHTTPServer


class PoseServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.p=Pipeline(Path(self.tmp.name),30)
        self.service=configure_pose(self.p,'external')
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);self.server.pipeline=self.p;self.server.source=None
        self.thread=threading.Thread(target=self.server.serve_forever);self.thread.start()
    def tearDown(self):
        self.service.close();self.server.shutdown();self.server.server_close();self.thread.join()
        self.p.memory.close();self.tmp.cleanup()
    def post(self,path,data):
        conn=http.client.HTTPConnection(*self.server.server_address,timeout=3)
        conn.request('POST',path,json.dumps(data).encode(),{'Content-Type':'application/json'})
        response=conn.getresponse();body=json.loads(response.read());conn.close();return response.status,body
    def observation(self,t,angle=30):
        return self.post('/pose/observations',dict(source_ts=t,image_size=[1000,600],people=[person(angle)]))
    def test_alert_motion_request_question_ack_and_events(self):
        for t in [0,.4,.8]:status,out=self.observation(t)
        self.assertEqual(status,200);event=out['event'];self.assertTrue(event)
        state=self.p.snapshot();self.assertEqual(state['motion_requests'][0]['status'],'awaiting-device-adapter')
        self.assertFalse(state['motion_requests'][0]['executed'])
        self.assertEqual(state['alert']['stage'],'posture')
        import subprocess
        script="const m=require('./assistant/display/glasses/src/hud/model').model(JSON.parse(process.argv[1]));if(m.card.title!=='先站稳，需要休息吗？')process.exit(1)"
        subprocess.run(['node','-e',script,json.dumps(state)],check=True)
        self.assertEqual(self.post('/pose/ack',dict(incident_id='old',response='okay'))[0],400)
        self.assertEqual(self.post('/pose/ack',dict(incident_id=event['incident_id'],response='okay'))[0],200)
        self.assertEqual(len(self.p.memory.rows("SELECT * FROM events WHERE type='suspected_side_lean'")),1)
    def test_modes_discard_inflight_results_and_external_input(self):
        revision=self.service.revision;self.p.set_mode('voice')
        self.assertEqual(self.observation(0)[0],400)
        self.p.set_mode('vision')
        self.assertEqual(self.service.accept([person()],[1000,600],0,generation=0)['reason'],'mode-changed')
        self.assertEqual(self.service.accept([person()],[1000,600],0,revision=revision)['reason'],'pose-target-changed')
        self.assertEqual(self.p.state['pose']['people'],[])
    def test_stale_results_and_stale_preview_hidden(self):
        self.assertEqual(self.service.accept([person()],[1000,600],0,received=time.time()-5)['reason'],'stale-result')
        self.observation(0,0);self.p.state['pose']['updated_at']=time.time()-5
        state=self.p.snapshot()['pose'];self.assertEqual(state['status'],'stale');self.assertEqual(state['people'],[])
    def test_target_selection_and_reset_do_not_touch_tasks_or_dialogue(self):
        self.assertEqual(self.post('/pose/target',dict(point=[.25,.5]))[0],200)
        self.assertEqual(self.post('/pose/target',dict(point=[-1,0]))[0],400)
        self.assertEqual(self.post('/pose/reset',{})[0],200)
        self.assertEqual(self.p.agent.tasks(),[]);self.assertEqual(self.p.memory.rows('SELECT * FROM dialogue'),[])
    def test_invalid_keypoint_payload_cannot_trigger_event(self):
        status,_=self.post('/pose/observations',dict(source_ts=0,image_size=[1000,600],people=[None]))
        self.assertEqual(status,400);self.assertFalse(self.p.state.get('posture_checkin'))
    def test_worker_errors_are_visible(self):
        def fail():raise RuntimeError('model missing')
        self.service.close();self.service=PoseService(self.p,fail,'rtmpose')
        self.service.thread.join(1)
        self.assertEqual(self.p.state['pose']['status'],'error')
        self.assertFalse(self.p.state.get('posture_checkin'))
    def test_latest_frame_worker_discards_queued_intermediates(self):
        entered=threading.Event();release=threading.Event();calls=[]
        class Model:
            def infer(inner,jpeg):
                calls.append(jpeg)
                if len(calls)==1:entered.set();release.wait(2)
                return [person()],[1000,600]
        self.service.close();self.service=PoseService(self.p,Model(),'test-local')
        self.service.offer(dict(jpeg=b'first',source_ts=0,frame_id=1,received=time.time(),mode_generation=0))
        self.assertTrue(entered.wait(1))
        self.service.offer(dict(jpeg=b'middle',source_ts=.2,frame_id=2,received=time.time(),mode_generation=0))
        self.service.offer(dict(jpeg=b'latest',source_ts=.4,frame_id=3,received=time.time(),mode_generation=0))
        release.set()
        until=time.time()+2
        while self.p.state['pose'].get('frame_id')!=3 and time.time()<until:time.sleep(.01)
        self.assertEqual(calls,[b'first',b'latest']);self.service.close();self.service.thread.join(1)
    def test_changed_target_fences_an_inflight_pose(self):
        revision=self.service.revision;self.service.select([.25,.5])
        result=self.service.accept([person()],[1000,600],0,revision=revision)
        self.assertEqual(result['reason'],'pose-target-changed');self.assertIsNone(self.service.monitor.last_ts)
    def test_continuous_local_ingress_has_no_ocr_backlog_and_stop_still_works(self):
        import io
        from PIL import Image
        out=io.BytesIO();Image.new('RGB',(64,64)).save(out,'JPEG')
        self.p.pose_only=True;self.p.state['deadline']=None
        with self.assertRaises(ValueError):self.p.submit(out.getvalue(),0,pose_revision=self.service.revision+1)
        self.assertEqual(self.p.submit(out.getvalue(),0),1)
        self.assertEqual(self.p.mailbox.pending_count(),0)
        self.p.stop()
        with self.assertRaises(ValueError):self.p.submit(out.getvalue(),.2)


if __name__=='__main__':unittest.main()
