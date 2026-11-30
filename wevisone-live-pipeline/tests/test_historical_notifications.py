import json
from pathlib import Path
import tempfile
import unittest
from assistant.pipeline import Pipeline
from assistant.decision.evidence import publish
from test_two_stage import track


class HistoricalNotifications(unittest.TestCase):
    def test_confirmation_keeps_history_sends_text_and_completes_task_once(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Pipeline(folder);p.agent.add('药店');p.state['source_ts']=9
            t=track('清泉药房');t.update(t_first=1,t_last=2,status='active')
            t['views']+=track('清泉药房',frame=2)['views']
            for v in t['views']:v.update(frame_path='old-frame.jpg',sharpness=1,quality=1)
            t['best_view']=t['views'][-1];p.entity_table[t['track_id']]=t
            entity=dict(canonical_name='清泉药房',category='药店',evidence={})
            result,saved=publish(p,t,entity,t['views'][-1])
            self.assertTrue(result['confirmable'])
            self.assertEqual(saved['status'],'verified')
            self.assertEqual([a['text'] for a in p.alerts],['刚才看到清泉药房'])
            self.assertTrue(p.alerts[0]['historical'])
            self.assertEqual(p.alerts[0]['track_ids'],[])
            self.assertEqual(p.memory.rows('SELECT status FROM intents')[0]['status'],'fulfilled')
            payload=json.loads(p.memory.rows('SELECT payload FROM alerts')[0]['payload'])
            self.assertTrue(payload['historical']);self.assertEqual(payload['track_ids'],[])
            self.assertEqual(p.hud(2)['highlights'],[])
            publish(p,t,entity,t['views'][-1])
            self.assertEqual(len(p.alerts),1)
            self.assertEqual(len(p.memory.rows('SELECT * FROM alerts')),1)
            p.memory.close()

    def test_one_late_frame_remains_unconfirmed(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Pipeline(folder);p.agent.add('奶茶');p.state['source_ts']=9
            t=track('清泉茶坊');t.update(t_first=1,status='active')
            t['views'][0].update(frame_path='old-frame.jpg',sharpness=1,quality=1)
            result,_=publish(p,t,dict(canonical_name='清泉茶坊',category='奶茶店',evidence={}),t['views'][0],channel='memory')
            self.assertFalse(result['confirmable']);self.assertFalse(p.alerts)
            self.assertFalse(p.memory.rows('SELECT * FROM alerts'))
            p.memory.close()
