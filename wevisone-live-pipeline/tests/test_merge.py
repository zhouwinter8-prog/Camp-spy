import io,json,tempfile,unittest
from pathlib import Path
from PIL import Image
from assistant.understanding.text_classifier import TextClassifier
from assistant.understanding.grounding import ground
from assistant.agent.core import Agent
from assistant.agent import storage
from assistant.memory.store import UnifiedMemory
from tests.unified_helpers import envelope
from assistant.agent.fallback import action

class Engine:
    def __init__(self,raw):self.raw=raw;self.calls=[]
    def generate(self,*args,**kwargs):
        self.calls.append((args,kwargs));return dict(raw=self.raw,gpu_seconds=.01)

class MergeTests(unittest.TestCase):
    def test_classifier_cache_normalized_text(self):
        e=Engine('{"category":"奶茶店"}');c=TextClassifier(e)
        r=c.classify(['茶饮',' 茶饮 ','茶饮'])
        self.assertEqual(len(e.calls),1)
        self.assertEqual([v['cached'] for v in r['results']],[False,True,True])
    def test_board_crop_native_coordinates_and_negative(self):
        b=io.BytesIO();Image.new('RGB',(1920,1080)).save(b,'JPEG')
        for present in (True,False):
            class LocateVerify(Engine):
                def generate(self,*args,**kwargs):
                    self.calls.append((args,kwargs))
                    return dict(raw=json.dumps(dict(bbox_2d=[200,200,400,400]) if len(self.calls)==1 else dict(present=present,direction='右',arrow_visible=False)),gpu_seconds=.01)
            e=LocateVerify('');r=ground(e,b.getvalue(),['restroom sign'],[dict(box=[10,20,110,70])])
            self.assertEqual(len(r['objects']),int(present))
            if present:
                self.assertEqual(r['objects'][0]['canonical_name'] if 'canonical_name' in r['objects'][0] else r['objects'][0]['visual_reading'],'厕所')
                self.assertEqual(r['objects'][0]['arrow_direction'],'未知')
                self.assertNotEqual(r['objects'][0]['box'],[20,40,220,140])
    def test_pending_decision_uses_single_model_call(self):
        with tempfile.TemporaryDirectory() as d:
            m=UnifiedMemory(Path(d)/'m.sqlite','merge','2026-11-07');seen=[]
            def brain(ctx):
                seen.append(ctx)
                return envelope(action('cancel'))
            a=Agent(m,brain);storage.put(m,'pending',dict(type='confirm',actions=[dict(action='clear_all')]))
            a.command('先维持这样吧')
            self.assertEqual(len(seen),1);self.assertIsNone(storage.get(m,'pending'));m.close()
    def test_native_ocr_returns_tracking_coordinates(self):
        from assistant.perception.ocr import PPRecognizer
        reader=PPRecognizer()
        reader.engine=lambda _:([[[[20,40],[220,40],[220,140],[20,140]],'新招牌',.99]], [.1,.1,.1])
        b=io.BytesIO();Image.new('RGB',(1920,1080)).save(b,'JPEG')
        reader.decode=lambda jpeg:(jpeg,1920,1080)
        r=reader.scan(b.getvalue());self.assertEqual(r['texts'][0]['box'],[20,40,220,140]);self.assertEqual(r['input_size'],[1920,1080])
    def test_complete_without_target_only_unique_task(self):
        with tempfile.TemporaryDirectory() as d:
            m=UnifiedMemory(Path(d)/'m.sqlite','merge','2026-11-07')
            brain=lambda ctx:envelope(action('complete_task',reference='recent'))
            a=Agent(m,brain);a.add('药店');a.command('已经办妥');self.assertFalse(a.tasks());m.close()
    def test_unseen_name_is_search_target_not_observation(self):
        with tempfile.TemporaryDirectory() as d:
            m=UnifiedMemory(Path(d)/'m.sqlite','merge','2026-11-07')
            brain=lambda ctx:envelope(action('add_task',target='晨风书屋'))
            a=Agent(m,brain);a.command('帮我找晨风书屋');self.assertEqual(a.tasks()[0]['kind'],'按名称查找');self.assertEqual('找 晨风书屋',a.state['agent']['reply']);self.assertFalse(m.rows('SELECT * FROM entities'));m.close()
