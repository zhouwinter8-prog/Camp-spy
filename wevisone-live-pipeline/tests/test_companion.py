"""Real Python bridge -> real Xiaoci server -> isolated fake model HTTP provider."""
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from assistant.pipeline import Pipeline
from assistant.input.server import Handler
from assistant.input.voice import VoiceInput
from assistant.companion import CompanionClient, configure, sync, respond
from assistant.agent import storage
from tests.unified_helpers import envelope


class Provider(BaseHTTPRequestHandler):
    calls=[]
    def log_message(self,*args): pass
    def do_POST(self):
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.calls.append(data)
        self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
        output='[[gentle]]\n我在，慢慢说。'
        if '独立 Memory Agent' in data['messages'][0]['content']:
            utterance=json.loads(data['messages'][-1]['content'])['utterance']
            output=json.dumps(dict(facts=[dict(evidence=utterance,kind='preference',tags=['雨声'],lifetime='durable',value='retain')]
                                   if utterance=='我一直喜欢雨声。' else []),ensure_ascii=False)
        elif data['messages'][-1]['content']=='你记得我喜欢什么声音吗' and '我一直喜欢雨声。' in str(data['messages']):
            output='[[gentle]]\n记得，你喜欢雨声。[[memory:R1]]'
        # Tests do not claim model quality: validate the actual transport and prompt boundary.
        raw=('data: '+json.dumps({'choices':[{'delta':{'content':output},'finish_reason':None}]},ensure_ascii=False)+'\n\n'+
             'data: '+json.dumps({'choices':[{'delta':{},'finish_reason':'stop'}]})+'\n\ndata: [DONE]\n\n').encode()
        self.wfile.write(raw)


class CompanionIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.provider=ThreadingHTTPServer(('127.0.0.1',0),Provider)
        cls.pt=threading.Thread(target=cls.provider.serve_forever);cls.pt.start()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        cls.url=f'http://127.0.0.1:{port}'
        root=Path(__file__).resolve().parents[2]/'companion-demo'
        env=dict(os.environ,PORT=str(port),COMPANION_DATA_DIR=cls.tmp.name,LLM_API_KEY='integration-fake',
                 LLM_BASE_URL=f'http://127.0.0.1:{cls.provider.server_port}',LLM_MODEL='fake',
                 COMPANION_MEDIA_DISABLED='true',MEMORY_VECTOR_ENABLED='false',CONVERSATION_SAFETY_ENABLED='false',
                 CHAT_DAILY_ROUNDS='100',TRIAL_WORKER_KEY='')
        cls.log=open(Path(cls.tmp.name)/'server.log','w',encoding='utf-8')
        cls.node=subprocess.Popen(['node','server.mjs'],cwd=root,env=env,stdout=cls.log,stderr=cls.log)
        cls.client=CompanionClient(cls.url)
        until=time.monotonic()+12
        while time.monotonic()<until:
            try: cls.client.json('/api/status');return
            except Exception:
                if cls.node.poll() is not None:break
                time.sleep(.1)
        cls.tearDownClass();raise RuntimeError('isolated companion failed to start')

    @classmethod
    def tearDownClass(cls):
        cls.node.terminate();cls.node.wait(5);cls.log.close()
        cls.provider.shutdown();cls.provider.server_close();cls.pt.join();cls.tmp.cleanup()

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.p=Pipeline(Path(self.tmp.name),30)
        configure(self.p,self.url,conversation='bridge-tests')
        self.p.agent.brain=lambda c:envelope(dict(action='none'))
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.pipeline=self.p;self.server.source=None
        self.t=threading.Thread(target=self.server.serve_forever);self.t.start()

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.t.join()
        self.p.memory.close();self.tmp.cleanup()

    def request(self,path,payload=None):
        c=http.client.HTTPConnection(*self.server.server_address,timeout=10)
        c.request('POST' if payload is not None else 'GET',path,json.dumps(payload).encode() if payload is not None else None,
                  {'Content-Type':'application/json'})
        r=c.getresponse();raw=r.read();c.close()
        return r.status,json.loads(raw)

    def test_text_voice_hud_and_memory_confirmation_transport(self):
        status,out=self.request('/command',dict(text='今天很累'))
        self.assertEqual(status,200);self.assertEqual(out['reply'],'我在，慢慢说。')
        state=self.request('/state')[1]
        self.assertTrue(state['agent']['companion']);self.assertEqual(state['agent']['expression'],'gentle')
        class ASR:
            def transcribe(inner,pcm):return dict(text='想聊聊',error=None)
        self.p.voice_input=VoiceInput(self.p,ASR())
        import struct
        self.assertEqual(self.p.voice_input.transcribe(struct.pack('<h',2000)*4800)['reply'],'我在，慢慢说。')
        self.assertEqual(self.request('/companion/memory/proposals')[0],200)
        self.assertEqual(self.request('/companion/memory/confirm',dict(id='absent',consent=True))[0],502)
        script="const m=require('./assistant/display/glasses/src/hud/model').model(JSON.parse(process.argv[1]));if(m.card.title!=='我在，慢慢说。'||m.eye!=='standby')process.exit(1)"
        subprocess.run(['node','-e',script,json.dumps(state)],check=True)

    def test_task_result_pending_and_service_failure_are_preserved(self):
        self.p.agent.brain=lambda c:envelope(dict(action='add_task',target='咖啡店'))
        self.request('/command',dict(text='帮我找咖啡店'))
        self.assertEqual(len(self.p.agent.tasks()),1)

        self.assertFalse(self.p.state['agent'].get('companion',False))
        self.p.agent.brain=lambda c:envelope(dict(action='clear_all'))
        self.request('/command',dict(text='清空所有任务'))
        self.assertEqual(self.p.state['agent']['options'],['确认','取消'])
        self.request('/companion/chat',dict(text='先聊聊'))
        self.assertIsNotNone(storage.get(self.p.memory,'pending'));self.assertEqual(len(self.p.agent.tasks()),1)
        self.assertEqual(self.p.state['agent']['options'],['确认','取消'])
        self.p.companion.chat=lambda *a:(_ for _ in ()).throw(TimeoutError())
        self.p.agent.brain=lambda c:envelope(dict(action='none'))
        result=self.request('/command',dict(text='你好'))
        self.assertEqual(result[0],200);self.assertEqual(self.p.state['companion']['status'],'error')
        self.assertEqual(len(self.p.agent.tasks()),1)

    def test_personal_memory_confirmation_recall_and_forgetting(self):
        self.request('/companion/chat',dict(text='我一直喜欢雨声。'))
        until=time.monotonic()+12
        proposal=None
        while time.monotonic()<until:
            proposal=next((p for p in self.request('/companion/memory/proposals')[1] if p['evidence']=='我一直喜欢雨声。'),None)
            if proposal:break
            time.sleep(.2)
        self.assertIsNotNone(proposal)
        self.assertEqual(self.request('/companion/memory/confirm',dict(id=proposal['id'],consent=True))[0],200)
        self.request('/companion/chat',dict(text='你记得我喜欢什么声音吗'))
        self.assertIn('我一直喜欢雨声。',str(Provider.calls[-1]['messages']))
        self.assertTrue(self.p.state['companion']['memorySources'])
        self.p.agent.brain=lambda c:envelope(dict(action='query_memory',kind='profile'))
        self.request('/command',dict(text='你记得我喜欢什么声音吗'))
        self.assertTrue(self.p.state['agent'].get('companion'))
        self.assertTrue(self.p.state['companion']['memorySources'])
        self.assertEqual(self.request('/companion/memory/feedback',dict(id=proposal['source'],action='forget'))[0],200)
        self.request('/companion/chat',dict(text='你记得我喜欢什么声音吗'))
        self.assertNotIn('我一直喜欢雨声。',str(Provider.calls[-1]['messages']))
    def test_visual_provenance_and_deletion_sync_and_exact_user_archive(self):
        m=self.p.memory
        row=m.record_understanding(dict(track_id='t',t_first=1,t_last=2),
            dict(entity=dict(status='verified',canonical_name='蓝鲸书店',category='未知',confidence=.95,direction='左侧',evidence={})),
            dict(box=[1,2,3,4],frame_path='test.jpg'))
        self.request('/companion/chat',dict(text='刚才看到蓝鲸书店了吗'))
        prompt=str(Provider.calls[-1]['messages'])
        self.assertIn('蓝鲸书店',prompt);self.assertIn('sensor',prompt)
        history=self.client.json('/api/history',dict(conversation='bridge-tests'))
        self.assertTrue(any(r['content']=='刚才看到蓝鲸书店了吗' for r in history))
        with m.lock:m.db.execute('DELETE FROM entities WHERE id=?',(row['id'],));m.db.commit()
        sync(self.p)
        self.request('/companion/chat',dict(text='现在有什么记录'))
        wearable=[x['content'] for x in Provider.calls[-1]['messages'] if '【随行助手接入】' in str(x['content'])][0]
        self.assertNotIn('蓝鲸书店',wearable)

    def test_late_reply_cannot_replace_new_hud(self):
        self.request('/companion/chat',dict(text='第一句'))
        rid=storage.get(self.p.memory,'request_id')
        self.p.agent.start_request('第二句','text')
        before=self.p.state['agent'].copy()
        self.assertEqual(respond(self.p,'第一句',rid,dict(reply='',status='',error=False),True),'旧请求已作废')
        self.assertEqual(self.p.state['agent'],before)


class ClientValidation(unittest.TestCase):
    def test_only_local_origins_and_valid_conversation(self):
        for url in ['https://example.com','http://127.0.0.1:8790/path','http://user@localhost:8790']:
            with self.assertRaises(ValueError):CompanionClient(url)
