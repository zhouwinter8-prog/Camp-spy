import unittest
import json
from assistant.display.hud import overlay_state
from assistant.intents.matching import compile_intents, entity_matches

class HUD(unittest.TestCase):

    def test_named_meal_and_other_clauses_are_independent(self):
        intents = compile_intents('找测试饭庄吃饭,找一杯奶茶店,然后找到厕所')
        self.assertEqual(len(intents), 3)
        name = next((i for i in intents if i['kind'] == '按名称查找'))
        self.assertEqual(name['rule']['canonical_contains'], '测试饭庄')
        self.assertFalse(entity_matches(dict(category='餐厅', canonical_name='另一餐厅'), name['rule']))
        self.assertTrue(entity_matches(dict(category='餐厅', canonical_name='测试饭庄'), name['rule']))

    def test_stale_and_future_boxes_hidden_but_task_retained(self):
        record = dict(intent_id=1, track_id='t', outcome='confirmed', created=1, source_ts=1, resolved_at=2)
        intent = dict(id=1, kind='餐厅', rule={'categories': ['餐厅']})
        track = dict(views=[dict(source_ts=1, box=[10, 20, 30, 40]), dict(source_ts=5, box=[40, 20, 60, 40])])

        def state(ts):
            return overlay_state({'t': track}, {'t': {'canonical_name': '任意餐厅', 'source_ts': 1}}, [record], [intent], ts)
        self.assertFalse(state(2)['highlights'])
        self.assertEqual(state(1)['highlights'][0]['box'], [10, 20, 30, 40])
        self.assertFalse(state(4)['highlights'])
        self.assertTrue(state(4)['tasks'][0]['confirmed'])
        self.assertEqual(state(5)['highlights'][0]['box'], [40, 20, 60, 40])

    def test_full_resolution_crop_focus_uses_same_padding(self):
        from assistant.display.hud import crop_focus
        box = crop_focus(dict(box=[100, 100, 200, 150], original_path='retained.jpg', original_size=[1920, 1080]))
        for a, b in zip(box, [1 / 7, 0.15, 6 / 7, 0.65]):
            self.assertAlmostEqual(a, b)
