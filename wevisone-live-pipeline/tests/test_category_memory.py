import json
from pathlib import Path
import tempfile
import unittest
from PIL import Image
from assistant.memory.categories import CategoryMemory
from assistant.pipeline import Pipeline
from assistant.decision.evidence import apply_coarse


class CategoryMemoryTests(unittest.TestCase):
    def test_http_bridge_uses_shared_category_memory_across_run_folders(self):
        from assistant.input.server import Pipeline as BridgePipeline
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);path=root/'shared.sqlite'
            first=BridgePipeline(root/'run1',category_memory_path=path)
            first.category_memory.remember('花鹿茶坊','奶茶店',dict(user=True));first.memory.close()
            second=BridgePipeline(root/'run2',category_memory_path=path)
            self.assertEqual(second.category_memory.lookup('花鹿茶坊')['category'],'奶茶店')
            second.memory.close()

    def test_persists_sources_and_conflicts_require_fresh_classification(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'categories.sqlite';m=CategoryMemory(path)
            self.assertTrue(m.remember('花鹿茶坊','奶茶店',dict(entity_id=7)))
            self.assertFalse(m.remember('花鹿茶坊','奶茶店',dict(entity_id=8)))
            hit=CategoryMemory(path).lookup('花鹿茶坊 NAUUE')
            self.assertEqual(hit['source'],dict(entity_id=7))
            self.assertEqual(hit['category'],'奶茶店')
            self.assertIsNone(m.lookup('花鹿茶坊药店'))
            self.assertIsNone(m.lookup('花庇茶坊'))
            m.remember('花鹿茶坊','药店',dict(entity_id=9))
            self.assertIsNone(m.lookup('花鹿茶坊'))
            self.assertFalse(m.remember('未知店','未知',dict(entity_id=10)))

    def test_multiple_visible_names_do_not_share_a_category_by_accident(self):
        with tempfile.TemporaryDirectory() as folder:
            m=CategoryMemory(Path(folder)/'categories.sqlite')
            m.remember('BlueCup','咖啡店',dict(user=True))
            m.remember('花鹿茶坊','奶茶店',dict(user=True))
            self.assertEqual(m.lookup('BLUECUP')['category'],'咖啡店')
            self.assertIsNone(m.lookup('BlueCups'))
            self.assertIsNone(m.lookup('BlueCup 花鹿茶坊'))

    def test_learn_then_reuse_in_new_session_without_gpu_or_old_locations(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);knowledge=root/'categories.sqlite'
            image=root/'frame.jpg';Image.new('RGB',(960,540),'white').save(image)
            def frame(fid):
                return dict(frame_id=fid,source_ts=(fid-1)*.5,frame_path=str(image),original_path=str(image),original_size=(960,540),coordinate_space='original')
            def observation(p,fid,text,confidence):
                f=frame(fid);p.state['source_ts']=f['source_ts']
                p.observe(f,[dict(text=text,confidence=confidence,box=[100,100,250,160])])
                return next(t for t in p.entity_table.values() if t['kind']=='text')
            first=Pipeline(root/'first',category_memory_path=knowledge)
            first.agent.add('奶茶')
            track=observation(first,1,'花鹿茶坊',.96)
            item=dict(track_id=track['track_id'],text='花鹿茶坊',view=track['views'][-1],source_ts=0,enqueued_at=0)
            apply_coarse(first,[item],dict(coarse_results=[dict(category='奶茶店',canonical_name='花鹿茶坊',confidence=.9,model='recorded-model',parse_failed=False)]),0,'realtime')
            self.assertIsNone(first.category_memory.lookup('花鹿茶坊'))
            observation(first,2,'花鹿茶坊',.96)
            self.assertEqual(first.category_memory.lookup('花鹿茶坊')['category'],'奶茶店')
            first.memory.close()

            second=Pipeline(root/'second',category_memory_path=knowledge)
            second.agent.add('奶茶')
            self.assertFalse(second.entity_table)
            observation(second,1,'花鹿茶坊 NAUE',.64)
            self.assertEqual([a['stage'] for a in second.alerts],['hint'])
            observation(second,2,'花鹿茶坊 NAUUE',.68)
            self.assertEqual([a['stage'] for a in second.alerts],['hint','confirm'])
            self.assertEqual(second.alerts[-1]['source_ts'],.5)
            self.assertFalse(second.fast_pending)
            self.assertFalse(second.scheduler.pending)
            self.assertFalse(second.calls)
            self.assertEqual(len(second.memory.rows("SELECT * FROM events WHERE type='category_memory_hit'")),2)
            second.memory.close()

    def test_reflection_does_not_use_known_category(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Pipeline(folder);p.category_memory.remember('花鹿茶坊','奶茶店',dict(user=True));p.agent.add('奶茶')
            image=Path(folder)/'frame.jpg';Image.new('RGB',(960,540),'white').save(image)
            p.state['source_ts']=0
            p.observe(dict(frame_id=1,source_ts=0,frame_path=str(image)),[dict(text='花鹿茶坊',confidence=.99,box=[100,100,250,160],reflection=True)])
            self.assertFalse(p.alerts)
            self.assertFalse(p.memory.rows("SELECT * FROM events WHERE type='category_memory_hit'"))
            p.memory.close()
