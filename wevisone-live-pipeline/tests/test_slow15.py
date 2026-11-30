import unittest
import json
import tempfile
from pathlib import Path
from assistant.scheduling.queue import departure_source, deadline_key, TrackScheduler
from assistant.understanding.text_classifier import confirmation_supported
from assistant.decision.rules import TwoStage
from assistant.display.hud import overlay_state

class Slow15(unittest.TestCase):

    def test_departure_uses_observed_motion_and_wall_scale(self):
        t = dict(views=[dict(source_ts=0, box=[700, 100, 800, 150]), dict(source_ts=1, box=[800, 100, 900, 150])])
        self.assertAlmostEqual(departure_source(t), 2.6)
        self.assertAlmostEqual(deadline_key(t, 100, 1.5, 101, 1)[1], 2.6)

    def test_entity_conflict_blocks_fragment_confirmation(self):
        alerts = []
        layer = TwoStage(lambda *_: None, alerts.append)
        i = [dict(id=1, rule={'categories': ['奶茶店']})]
        from test_two_stage import track
        a=track('任意店');a.update(track_id='a')
        b = dict(a, track_id='b',t_last=2,views=[dict(a['views'][0],frame_id=2,source_ts=2)])
        layer.resolve(a, dict(status='verified', category='餐厅', canonical_name='任意店'), i)
        layer.hint(b, dict(text='任意店', category='奶茶店'), i)
        layer.resolve(b, dict(status='verified', category='奶茶店', canonical_name='任意店', confirmable=True), i)
        self.assertFalse(any((x['stage'] == 'confirm' for x in alerts)))

    def test_confirmed_entity_uses_current_fragment_box(self):
        tracks = {'a': dict(entity_id='e', views=[dict(source_ts=1, box=[1, 1, 50, 50])]), 'b': dict(entity_id='e', views=[dict(source_ts=10, box=[100, 10, 150, 50])])}
        records = [dict(track_id='a', entity_id='e', intent_id=1, outcome='confirmed', created=1, source_ts=1)]
        state = overlay_state(tracks, {'e': dict(canonical_name='任意店')}, records, [dict(id=1, kind='奶茶店', rule={})], 10)
        self.assertEqual(len(state['highlights']), 1)
        self.assertEqual(state['highlights'][0]['track_id'], 'b')
        self.assertEqual(state['highlights'][0]['box'], [100, 10, 150, 50])

    def test_bare_name_and_conflicting_words_do_not_confirm(self):
        self.assertFalse(confirmation_supported('未知牌', '奶茶店'))
        self.assertFalse(confirmation_supported('现炒更好吃', '奶茶店'))
        self.assertTrue(confirmation_supported('任意奶茶', '奶茶店'))

    def test_constant_scene_does_not_repeat_icon_work(self):
        from assistant.pipeline import Pipeline
        from PIL import Image
        import io
        buf = io.BytesIO()
        Image.new('RGB', (32, 32)).save(buf, 'JPEG')
        with tempfile.TemporaryDirectory() as d:
            p = Pipeline(d, 10)
            p.blind_icons = True
            p.command('找厕所')
            for i in range(10):
                p.submit(buf.getvalue(), i * 0.5)
                p.observe(p.latest,[])
            self.assertEqual([g['source_ts'] for g in p.ground_pending], [0])
            p.memory.close()

    def test_heldout_cached_storefront_names_are_conservative(self):
        for name, category in [('LEGO', '玩具店'), ('Tabi', '奶茶店'), ('Roca', '奶茶店')]:
            self.assertFalse(confirmation_supported(name, category))
        self.assertTrue(confirmation_supported('BEAUTY&SALON', '美发店'))

    def test_icon_budget_and_geometry(self):
        from assistant.intents.realtime_policy import IconBudget, IconConfig, reasonable_box
        b = IconBudget(IconConfig(window_s=20, gpu_fraction=.3))
        self.assertTrue(b.available(0))
        b.charge(0, 3.3)
        self.assertFalse(b.available(1))
        self.assertTrue(b.available(21))
        self.assertFalse(reasonable_box([-1, 0, 20, 20], 960, 540))
        self.assertFalse(reasonable_box([0, 0, 960, 540], 960, 540))
        self.assertTrue(reasonable_box([100, 100, 120, 130], 960, 540))

    def test_one_model_frame_is_not_confirmation_despite_cpu_tracking(self):
        from test_two_stage import track
        alerts=[];layer=TwoStage(lambda *_:None,alerts.append)
        t=track('');t.update(kind='object')
        entity=dict(canonical_name='钱包',category='物品',evidence=dict(model_frame_id=1,present=True))
        intents=[dict(id=1,rule={'canonical_contains':'钱包'})]
        layer.resolve(t,entity,intents)
        t['views']+=track('',2)['views'];t['t_last']=2
        result=layer.resolve(t,entity,intents)
        self.assertFalse(result['confirmable'])
        entity['evidence']['model_frame_id']=2
        self.assertTrue(layer.resolve(t,entity,intents)['confirmable'])
        self.assertEqual([a['stage'] for a in alerts],['hint','confirm'])

    def test_icon_candidates_keep_latest_two(self):
        from assistant.pipeline import Pipeline
        with tempfile.TemporaryDirectory() as d:
            p = Pipeline(d, 10)
            p.blind_icons = True
            p.command('找厕所')
            for i in range(5):
                from assistant.perception.ground_trigger import queue_board
                queue_board(p,dict(source_ts=i * 5, frame_id=i,visual_change=True),i)
            self.assertEqual([g['source_ts'] for g in p.ground_pending], [20])
            self.assertEqual(len(p.memory_pending),4)
            p.memory.close()

    def test_expired_work_moves_to_memory_without_realtime_dispatch(self):
        from assistant.pipeline import Pipeline
        import time
        with tempfile.TemporaryDirectory() as d:
            p = Pipeline(d, 30)
            now = time.time()
            p.feed_epoch = now - 100
            p.state['source_ts']=100
            p.calls=[dict(gpu_seconds=100)]
            v = dict(source_ts=0, frame_id=1, box=[100, 100, 150, 150], confidence=0.9, text='测试店', quality=10)
            t = dict(track_id='expired', entity_id='e', views=[v], best_view=v, first_readable_view=v, first_readable=0, t_first=0, t_last=0, status='active')
            p.tracker.tracks['expired'] = t
            p.scheduler.offer(t, now - 20, 1.0)
            batch, fast, ground, done, channel = p.select_work(now)
            self.assertFalse(batch)
            self.assertIn(('precise', 'expired'), p.memory_pending)
            self.assertIn(('precise', 'expired'), p.expired_keys)
            p.memory.close()
