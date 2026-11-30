"""Executor contracts use explicit fake-model outputs, never a hidden intent parser."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant.agent import storage
from assistant.agent.core import Agent, act, plan
from assistant.memory.store import UnifiedMemory
from tests.unified_helpers import envelope as plan
from assistant.scheduling.dialogue import DialogueQueue


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'm.sqlite'
        self.m = UnifiedMemory(self.path, 'd1', '2026-11-07')
        self.a = Agent(self.m, lambda context: plan(act('none'), reply='我在听'))

    def tearDown(self):
        self.m.close()
        self.tmp.cleanup()

    def issue(self, *actions, text='任意输入', reply='已处理', confirm=False):
        self.a.brain = lambda context: plan(*actions, reply=reply, confirm=confirm)
        return self.a.command(text)

    def entity(self, name='茶店', category='奶茶店'):
        track = dict(track_id=name, t_first=1, t_last=2)
        entity = dict(status='verified', canonical_name=name, category=category,
                      confidence=.9, direction='左侧', evidence={})
        return self.m.record_understanding(track, dict(entity=entity),
                                           dict(box=[1, 2, 3, 4], frame_path='evidence.jpg'))

    def test_task_lifecycle_correction_focus(self):
        self.issue(act('add_task', target='厕所'), act('add_task', target='奶茶'))
        self.issue(act('replace_task', old_target='奶茶', new_target='咖啡'))
        self.issue(act('replace_task', old_target='咖啡', new_target='奶茶'))
        self.assertEqual({item['kind'] for item in self.a.tasks()}, {'厕所标识', '奶茶店'})
        self.issue(act('set_focus', target='厕所', mode='priority'))
        self.assertEqual(self.a.tasks()[0]['priority'], 100)
        self.issue(act('clarify', options=['暂停一项', '暂停全部']))
        self.assertEqual(self.a.state['agent']['status'], '待确认')

    def test_confirmation_persistent(self):
        self.a.add('奶茶')
        self.issue(act('clear_all'))
        self.a = Agent(self.m)
        self.issue(act('cancel'))
        self.assertEqual(len(self.a.tasks()), 1)
        self.issue(act('clear_all'))
        self.issue(act('confirm'))
        self.assertFalse(self.a.tasks())

    def test_request_stale(self):
        entered = threading.Event()
        release = threading.Event()
        def brain(context):
            if context['input'] == 'old':
                entered.set()
                release.wait(2)
                return plan(act('add_task', target='咖啡'))
            return plan(act('add_task', target='厕所'))
        self.a.brain = brain
        thread = threading.Thread(target=self.a.command, args=('old',))
        thread.start()
        self.assertTrue(entered.wait(1))
        self.a.command('new', source='voice')
        release.set()
        thread.join(2)
        self.assertEqual([item['kind'] for item in self.a.tasks()], ['厕所标识'])
        self.assertEqual(self.a.state['agent']['request_id'], 2)
        self.assertEqual(self.a.state['agent']['source'], 'voice')

    def test_failure_and_malformed(self):
        self.a.brain = lambda context: (_ for _ in ()).throw(TimeoutError('real timeout'))
        reply = self.a.command('找奶茶')
        self.assertEqual(len(self.a.tasks()), 1)
        self.assertIn('TimeoutError', self.a.state['agent']['error'])
        self.assertLessEqual(len(reply), 12)
        self.a.brain = lambda context: 'bad'
        self.a.command('找厕所')
        self.assertEqual(len(self.a.tasks()), 2)
        self.assertTrue(self.a.state['agent']['fallback'])

    def test_forget_profile_and_history(self):
        self.issue(act('set_profile', key='drink_wish', value='奶茶'))
        self.issue(act('set_profile', key='drink_wish', value='咖啡'))
        self.issue(act('forget', scope='profile', target='奶茶'))
        self.assertEqual([row['value'] for row in self.m.rows('SELECT * FROM profile_history')], ['咖啡'])

    def test_recall_and_forget(self):
        self.entity()
        self.issue(act('query_memory', target='茶店'))
        self.assertEqual(self.a.state['agent']['evidence'][0]['screenshot'], 'evidence.jpg')
        self.issue(act('forget', target='茶店', scope='memory'))
        self.assertEqual(len(self.m.entities_as_of(1e12)), 1)
        self.issue(act('confirm'))
        self.assertEqual(self.m.entities_as_of(1e12), [])
        self.assertIn('没看到', self.issue(act('query_memory', target='不存在的店')))

    def test_preference_dedup_reopen(self):
        self.issue(act('set_profile', key='drink_wish', value='奶茶'))
        entity = self.entity()
        self.assertIsNotNone(self.a.suggest(entity))
        self.assertIsNone(Agent(self.m).suggest(entity))
        self.m.close()
        self.m = UnifiedMemory(self.path, 'd2', '2026-11-08')
        self.a = Agent(self.m)
        self.issue(act('query_memory', kind='profile', key='drink_wish', day_offset=-1))
        self.assertEqual(self.a.state['agent']['evidence'][0]['value'], '奶茶')
        self.issue(act('query_memory', kind='observations', day_offset=-1))
        self.assertEqual(self.a.state['agent']['evidence'][0]['canonical_name'], '茶店')

    def test_clarification_selection(self):
        self.a.add('咖啡')
        self.a.add('奶茶')
        self.issue(act('clarify', options=['保留一项', '保留两项']))
        self.issue(act('remove_task', target='咖啡'))
        self.assertEqual([item['kind'] for item in self.a.tasks()], ['奶茶店'])

    def test_conflict_does_not_clear(self):
        self.a.add('咖啡')
        self.issue(act('clear_all'), act('remove_task', target='咖啡'))
        self.assertEqual(len(self.a.tasks()), 1)
        self.assertGreater(len(self.a.state['agent']['options']), 1)

    def test_model_clear_cannot_execute(self):
        self.a.add('咖啡')
        self.issue(act('clear_all'), confirm=False)
        self.assertEqual(len(self.a.tasks()), 1)
        self.assertEqual(self.a.state['agent']['status'], '待确认')

    def test_queue_dispatch(self):
        queue = DialogueQueue()
        output = []
        thread = threading.Thread(target=lambda: output.append(queue.submit({'x': 1})))
        thread.start()
        backend = type('Backend', (), {'dialogue': lambda self, payload: payload})()
        self.assertTrue(queue.dispatch(backend))
        thread.join(1)
        self.assertEqual(output, [{'x': 1}])

    def test_unknown_replacement_becomes_named_task(self):
        self.a.add('咖啡')
        self.issue(act('replace_task', old_target='咖啡', new_target='不存在的类别'))
        self.assertEqual([item['kind'] for item in self.a.tasks()], ['按名称查找'])

    def test_profile_correction_and_selective_forget(self):
        self.issue(act('set_profile', key='drink_wish', value='奶茶'))
        self.issue(act('set_profile', key='drink_wish', value='咖啡'))
        self.issue(act('set_profile', key='health', value='疲劳'))
        self.issue(act('forget', scope='profile', target='奶茶'))
        self.assertEqual({row['value'] for row in self.m.rows('SELECT * FROM profile')}, {'咖啡', '疲劳'})
        self.issue(act('query_memory', kind='profile', key='health'))
        self.assertEqual(self.a.state['agent']['evidence'][0]['value'], '疲劳')

    def test_forget_completed_task(self):
        self.a.add('奶茶')
        self.issue(act('complete_task', target='奶茶'))
        self.issue(act('forget', scope='task', target='奶茶'))
        self.assertEqual(self.m.rows('SELECT * FROM intents'), [])
        self.assertEqual(self.m.rows('SELECT * FROM intent_history'), [])

    def test_notification_dedup_persisted(self):
        from assistant.pipeline import Pipeline
        pipeline = Pipeline(Path(self.tmp.name) / 'pipeline')
        payload = dict(intent=1, stage='confirm', canonical_name='奶茶',
                       category='奶茶店', source_ts=1, alert_id='one')
        pipeline.emit_alert(payload)
        pipeline.emit_alert(dict(payload, alert_id='two'))
        self.assertEqual(len(pipeline.alerts), 1)
        pipeline.memory.close()
        pipeline = Pipeline(Path(self.tmp.name) / 'pipeline')
        pipeline.emit_alert(payload)
        self.assertEqual(pipeline.alerts, [])
        pipeline.memory.close()

    def test_queue_skips_stale(self):
        queue = DialogueQueue()
        output = []
        def submit():
            try:
                queue.submit({'request_id': 1})
            except RuntimeError as error:
                output.append(str(error))
        thread = threading.Thread(target=submit)
        thread.start()
        self.assertTrue(queue.dispatch(object(), current_request=2))
        thread.join(1)
        self.assertEqual(output, ['request superseded'])

    def test_failure_injection_marked(self):
        from assistant.config import CONFIG
        with patch.dict(CONFIG['agent'], inject_failure=True):
            self.a.command('找厕所')
        self.assertTrue(self.a.state['agent']['injected'])
        self.assertTrue(self.a.state['agent']['fallback'])
        self.assertEqual(len(self.a.tasks()), 1)

    def test_named_targets_and_generic_restaurant(self):
        entity = self.entity('真实店名', '餐厅')
        self.issue(act('add_task', target='餐厅'))
        self.issue(act('add_task', target=entity['canonical_name']))
        self.assertEqual(json.loads(self.a.tasks()[-1]['rule'])['canonical_contains'], '真实店名')

    def test_forget_ambiguous_memory_requires_selection(self):
        self.entity('第一茶店')
        self.entity('第二茶店')
        self.issue(act('forget', reference='recent', scope='memory'))
        self.assertEqual(len(self.m.entities_as_of(1e12)), 2)
        self.assertEqual(len(self.a.state['agent']['options']), 2)
        self.issue(act('forget', target='第一茶店', scope='memory'))
        self.issue(act('confirm'))
        self.assertEqual(len(self.m.entities_as_of(1e12)), 1)

    def test_model_none_overrides_keyword_request(self):
        with patch('assistant.agent.core.fallback', side_effect=AssertionError('not allowed')):
            self.issue(act('none'), text='找奶茶和厕所')
        self.assertFalse(self.a.tasks())
        self.assertFalse(self.a.state['agent']['fallback'])

    def test_model_other_target_is_used(self):
        self.issue(act('add_task', target='药店'), text='找咖啡')
        self.assertEqual([row['kind'] for row in self.a.tasks()], ['药店'])
        self.assertFalse(self.a.state['agent']['fallback'])

    def test_unknown_target_becomes_named_task(self):
        self.issue(act('add_task', target='外星能量补给站'))
        self.assertEqual(self.a.tasks()[0]['kind'], '按名称查找')
        self.assertFalse(self.a.state['agent']['fallback'])

    def test_reference_zero(self):
        self.assertIn('没看到', self.issue(act('query_memory', reference='recent')))
        self.assertEqual(self.a.state['agent']['evidence'], [])

    def test_reference_one(self):
        entity = self.entity()
        self.issue(act('query_memory', reference='recent'))
        self.assertEqual(self.a.state['agent']['evidence'][0]['id'], entity['id'])

    def test_reference_many(self):
        self.entity('第一店')
        self.entity('第二店')
        self.issue(act('query_memory', reference='recent'))
        self.assertEqual(set(self.a.state['agent']['options']), {'第一店', '第二店'})
        self.assertFalse(self.a.state['agent']['fallback'])

    def test_missing_old_target_uses_last_change(self):
        self.a.add('奶茶')
        self.issue(act('add_task', target='咖啡'))
        self.issue(act('replace_task', old_target='未知旧目标', new_target='药店'))
        self.assertEqual({item['kind'] for item in self.a.tasks()}, {'奶茶店', '药店'})

    def test_missing_old_target_without_last_clarifies(self):
        self.a.add('奶茶')
        self.a.add('咖啡')
        self.issue(act('replace_task', old_target='未知旧目标', new_target='药店'))
        self.assertEqual(len(self.a.tasks()), 2)
        self.assertEqual(len(self.a.state['agent']['options']), 2)

    def test_unclear_confirmation_preserves_pending(self):
        self.a.add('奶茶')
        self.issue(act('clear_all'))
        self.issue(act('none'))
        self.assertEqual(storage.get(self.m, 'pending')['type'], 'confirm')
        self.assertEqual(len(self.a.tasks()), 1)
        self.issue(act('confirm'))
        self.assertFalse(self.a.tasks())

    def test_short_cards_keep_full_evidence(self):
        self.entity('很长的真实店名')
        reply = self.issue(act('query_memory'))
        self.assertLessEqual(len(reply), 12)
        self.assertEqual(self.a.state['agent']['evidence'][0]['confidence'], .9)

    def test_fallback_source_has_no_acceptance_phrases(self):
        import ast
        from assistant.agent import fallback as fallback_module
        from assistant.agent import brain
        forbidden = ['奶差', '腰不舒服', '前面那个', '中医馆']
        directory = Path(fallback_module.__file__).parent
        for source in directory.glob('*.py'):
            self.assertFalse(any(value in source.read_text() for value in forbidden), source.name)
        cases = json.loads((directory.parents[1] / 'eval/agent/cases.json').read_text())
        import re
        examples = re.findall(r'^用户：(.+)$', brain.SYSTEM, re.M)
        self.assertFalse({case['input'] for case in cases}.intersection(examples))

    def test_model_cannot_add_confirmation_to_ordinary_task(self):
        self.issue(act('add_task', target='药店'), confirm=True)
        self.assertEqual([task['kind'] for task in self.a.tasks()], ['药店'])
        self.issue(act('confirm'))
        self.assertEqual([task['kind'] for task in self.a.tasks()], ['药店'])

    def test_forget_matching_profile_history_keeps_unrelated_values(self):
        self.m.set_profile('preference', '此前记录的茶饮选择')
        self.m.set_profile('preference', '新的咖啡选择')
        self.issue(act('forget', scope='profile', target='茶饮'))
        self.assertEqual([row['value'] for row in self.m.rows('SELECT * FROM profile_history')], ['新的咖啡选择'])
