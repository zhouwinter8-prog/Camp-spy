import io,json,threading,unittest
from types import SimpleNamespace
from PIL import Image
from assistant.understanding.grounding import ground_stream
from assistant.input.server import ModalBackend


class GroundStream(unittest.TestCase):
    def test_candidate_arrives_before_crop_verification_with_one_localization(self):
        class Engine:
            def __init__(self):self.calls=0
            def generate(self,prompt,image,**kwargs):
                self.calls+=1
                raw={'objects':[{'id':0,'bbox_2d':[100,100,300,300]}]} if self.calls==1 else {'present':True}
                return dict(raw=json.dumps(raw),gpu_seconds=.1)
        engine=Engine();buffer=io.BytesIO();Image.new('RGB',(960,540)).save(buffer,'JPEG')
        events=ground_stream(engine,buffer.getvalue(),['object'],targets=[dict(query='object',target='任意物品',category='物品')])
        first=next(events)
        self.assertEqual(first['stage'],'candidate');self.assertEqual(engine.calls,1)
        self.assertTrue(first['result']['objects'][0]['provisional'])
        final=next(events)
        self.assertEqual(engine.calls,2);self.assertEqual(final['stage'],'final')
        self.assertEqual(final['result']['localization_calls'],1)
        self.assertAlmostEqual(final['result']['gpu_seconds'],.2)
        self.assertTrue(final['result']['objects'])

    def test_icon_confirmation_requires_visible_symbol_evidence(self):
        from assistant.understanding.grounding import ground
        class Engine:
            def generate(self,prompt,image,**kwargs):
                self.prompt=prompt
                return dict(raw=json.dumps(dict(present=True)),gpu_seconds=.1)
        buffer=io.BytesIO();Image.new('RGB',(960,540)).save(buffer,'JPEG')
        engine=Engine()
        result=ground(engine,buffer.getvalue(),['restroom sign'],
                      regions=[dict(query='restroom sign',box=[100,100,200,150],recheck_target=True)],
                      targets=[dict(query='restroom sign',target='厕所标识',category='厕所标识',object_type='icon')])
        self.assertFalse(result['objects'])
        self.assertIn('先描述实际可见的文字或图形',engine.prompt)

    def test_rpc_does_not_finish_on_progress_message(self):
        client=ModalBackend.__new__(ModalBackend)
        client.rpc_lock=threading.Lock();client.rpc_id=0;client.waiters={}
        class Input:
            def write(self,line):
                rid=json.loads(line)['id'];q=client.waiters[rid]
                q.put(dict(progress=True,result='candidate'))
                q.put(dict(progress=False,result='verified'))
            def flush(self):pass
        client.proc=SimpleNamespace(stdin=Input());progress=[]
        self.assertEqual(client.rpc('ground_stream',on_progress=progress.append),'verified')
        self.assertEqual(progress,['candidate']);self.assertFalse(client.waiters)


if __name__=='__main__':unittest.main()
