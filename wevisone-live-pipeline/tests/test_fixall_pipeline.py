import json
import tempfile
import unittest
from pathlib import Path
from assistant.display.hud import overlay_state
from assistant.understanding.text_classifier import TextClassifier
from assistant.intents.realtime_policy import best_reading
from assistant.agent.brain import validate

class FixAllPipelineTests(unittest.TestCase):
    def test_projection_filters_cancelled_and_preserves_completed(self):
        intents=[dict(id=i,kind='测试目标',rule='{}',status=s) for i,s in enumerate(['cancelled','pending','fulfilled'])]
        tasks=overlay_state({}, {}, [], intents,0)['tasks']
        self.assertEqual([t['id'] for t in tasks],[1,2]);self.assertEqual(tasks[1]['status'],'已完成')
    def test_confidence_outweighs_noisy_length(self):
        values=[dict(source_ts=1,text='孤立噪声加上很长广告词',confidence=.61),dict(source_ts=1.5,text='清晰店名',confidence=.97)]
        self.assertEqual(best_reading(dict(t_last=1.5,views=values))['text'],'清晰店名')
    def test_multiframe_script_consensus_rejects_single_read_cleanup(self):
        from assistant.intents.realtime_policy import consensus_name
        t=dict(t_last=2,views=[dict(source_ts=1,text='QW 清泉茶坊',confidence=.95),dict(source_ts=2,text='清泉茶坊 ZX',confidence=.95)])
        self.assertEqual(consensus_name(t,'清泉茶坊 ZX'),'清泉茶坊')
        t['views']=t['views'][:1]
        self.assertEqual(consensus_name(t,'清泉茶坊 ZX'),'清泉茶坊 ZX')
        self.assertEqual(consensus_name(t,'上海K11'),'上海K11')
    def test_model_cleanup_cannot_invent_name(self):
        class Engine:
            def generate(self,*a,**k):return dict(raw=json.dumps(dict(category='餐厅',name='不存在的名字')),gpu_seconds=.1)
        c=TextClassifier(Engine());r=c.classify(['门头原始文字'])['results'][0]
        self.assertEqual(r['canonical_name'],'门头原始文字')
    def test_name_cleanup_can_remove_observed_noise(self):
        class Engine:
            def generate(self,*a,**k):return dict(raw=json.dumps(dict(category='餐厅',name='清晰店名')),gpu_seconds=.1)
        r=TextClassifier(Engine()).classify(['xy 清晰店名 z'])['results'][0]
        self.assertEqual(r['canonical_name'],'清晰店名')
    def test_frame_transaction_rolls_back_partial_observations(self):
        from assistant.memory.store import UnifiedMemory
        with tempfile.TemporaryDirectory() as d:
            m=UnifiedMemory(Path(d)/'m.sqlite')
            with self.assertRaises(RuntimeError):
                with m.batch():
                    m.event('partial',{'frame':1})
                    raise RuntimeError('decode failed')
            self.assertEqual(m.rows("select * from events where type='partial'"),[])
            with m.batch():m.event('complete',{'frame':2})
            self.assertEqual(len(m.rows("select * from events where type='complete'")),1)
            m.close()
    def test_tracked_small_target_is_reverified_without_relocalizing(self):
        import io
        from PIL import Image
        from assistant.understanding.grounding import ground
        class Engine:
            calls=0
            def generate(self,*args,**kwargs):
                self.calls+=1
                return dict(raw=json.dumps(dict(present=True,direction='左',arrow_visible=False)),gpu_seconds=.1)
        b=io.BytesIO();Image.new('RGB',(1920,1080)).save(b,'JPEG');e=Engine()
        result=ground(e,b.getvalue(),['restroom sign'],[dict(box=[200,100,220,120],recheck_target=True)])
        self.assertEqual(e.calls,1);self.assertEqual(len(result['objects']),1)
        self.assertEqual(result['objects'][0]['arrow_direction'],'未知')
        self.assertEqual(result['objects'][0]['box'],[200,100,220,120])

    def test_standard_launcher_and_package_rebuild_are_explicit(self):
        from unittest.mock import patch
        import tools.bridge as launch
        self.assertTrue((launch.ROOT/'assistant/input/server.py').is_file())
        self.assertIn("sys.argv[1]=='package'",Path('tools/sdk.py').read_text())
