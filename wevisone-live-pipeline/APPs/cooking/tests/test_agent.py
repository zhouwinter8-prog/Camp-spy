"""Strict model boundary and actual local transactions; model calls use fixtures."""
import copy
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from cooking.agent import CookingAgent, InvalidPlan, validate_plan
from cooking.engine import ConflictError, KitchenStore
from cooking.profile import ProfileStore


def plan(*actions):
    return {'summary': '请确认更新', 'actions': list(actions), 'clarification': None}


class Model:
    metadata = {'provider': 'zion', 'model': 'test-model'}

    def __init__(self, result):
        self.result, self.calls = result, 0

    def interpret(self, payload):
        self.calls += 1
        self.payload = copy.deepcopy(payload)
        return copy.deepcopy(self.result)


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'meal.sqlite'
        self.store = KitchenStore(self.path)
        self.profile = ProfileStore(self.path)
        self.model = Model(plan({'op': 'meal.update', 'servings': 3, 'burners': 1, 'deadline': '18:40'}))
        self.agent = CookingAgent(self.store, self.profile, self.model)

    def tearDown(self):
        self.profile.close()
        self.store.close()
        self.tmp.cleanup()

    def send(self, text, rid='input'):
        return self.agent.process(text, 'text', self.store.snapshot()['revision'], rid)

    def decide(self, state, decision='confirm', rid='decision'):
        return self.agent.decide(state['proposal']['id'], decision, state['revision'], rid)

    def test_real_state_waits_for_confirmation_and_applies_atomically(self):
        before = self.store.snapshot()
        pending = self.send('今晚三位，一个炉头，提前二十分钟')
        self.assertEqual(pending['meal'], before['meal'])
        self.assertEqual(pending['status'], 'confirm')
        self.assertIn('18:40', pending['proposal']['summary'])
        done = self.decide(pending)
        self.assertEqual(done['meal']['servings'], 3)
        self.assertEqual(done['meal']['burners'], 1)
        self.assertEqual(done['meal']['deadline'], '18:40')
        self.assertIsNone(done['proposal'])
        again = self.agent.decide(pending['proposal']['id'], 'confirm', pending['revision'], 'decision')
        self.assertEqual(again, done)

    def test_direct_command_keeps_fast_path_and_invalidates_proposal(self):
        pending = self.send('今晚三位，一个炉头，提前二十分钟')
        updated = self.send('显示总览', 'fast')
        self.assertEqual(self.model.calls, 1)
        with self.assertRaises(ConflictError):
            self.decide(pending)
        self.assertEqual(self.store.snapshot()['revision'], updated['revision'])

    def test_question_previews_recipe_without_starting_meal(self):
        self.model.result = plan({'op': 'recipe.preview', 'dish': '辣椒炒肉'})
        before = self.store.snapshot()
        preview = self.send('我想知道辣椒炒肉怎么做')
        self.assertEqual(preview['response']['kind'], 'recipe')
        self.assertEqual(preview['response']['recipe']['name'], '辣椒炒肉')
        self.assertEqual(preview['meal'], before['meal'])
        self.assertIsNone(preview['proposal'])

    def test_preview_rejects_direct_and_model_step_actions_until_explicit_return(self):
        self.store.command('做番茄炒蛋')
        self.store.command('完成这一步')
        preview = self.send('查看菜谱：紫菜蛋花汤', 'preview')
        for index, text in enumerate(['完成这一步', '撤销上一步', '完成这一步']):
            blocked = self.send(text, 'blocked-' + str(index))
            self.assertEqual(blocked['response']['kind'], 'recipe')
            self.assertEqual(blocked['steps'], preview['steps'])
            self.assertIn('显示总览', blocked['message'])
        for action in [{'op': 'step.complete', 'step_id': preview['current_step']['id']}, {'op': 'step.undo'}]:
            with self.subTest(action=action):
                self.model.result = plan(action)
                before = self.store.snapshot()
                with self.assertRaisesRegex(InvalidPlan, '显示总览'):
                    self.send('刚才那步已经弄好了', 'model-' + action['op'])
                self.assertEqual(self.store.snapshot(), before)
                with self.assertRaisesRegex(InvalidPlan, '显示总览'):
                    validate_plan(plan({'op': 'layout.set', 'layout': 'overview'}, action), before, self.profile.snapshot(), '回去完成那步')
        self.send('显示总览', 'return')
        completed = self.send('完成这一步', 'complete-after-return')
        self.assertEqual(len(completed['confirmations']), len(preview['confirmations']) + 1)

    def test_model_payload_contains_bounded_same_meal_conversation_and_recipe_specs(self):
        self.send('做番茄炒蛋', 'meal')
        self.send('查看菜谱：紫菜蛋花汤', 'preview')
        self.model.result = plan({'op': 'meal.update', 'servings': 4})
        pending = self.send('今晚再多来两位客人', 'proposed')
        self.model.result = {'summary': '', 'actions': [], 'clarification': '你说的是刚才的紫菜蛋花汤吗？'}
        self.send('刚才那道菜怎么做', 'followup')
        payload = self.model.payload
        context = payload['conversation']
        self.assertEqual([row['user_text'] for row in context], ['做番茄炒蛋', '查看菜谱：紫菜蛋花汤', '今晚再多来两位客人'])
        self.assertTrue(all(set(row) == {'user_text', 'assistant_text', 'status', 'recipe_name'} for row in context))
        self.assertEqual(context[1]['recipe_name'], '紫菜蛋花汤')
        self.assertEqual(context[2]['status'], 'proposed')
        self.assertEqual(payload['meal']['servings'], 2)
        self.assertEqual(payload['response'], pending['response'])
        self.assertIn('尚未执行', payload['context_policy'])
        self.assertIn('recipe_name', payload['context_policy'])
        self.assertLessEqual(len(payload['recipe_specs']), 3)
        self.assertEqual(payload['recipe_specs']['辣椒炒肉']['base_servings'], 2)
        self.assertIn(('猪肉', 250, '克'), payload['recipe_specs']['辣椒炒肉']['ingredients'])

    def test_conversation_is_durable_bounded_and_cleared_at_meal_boundary(self):
        self.send('做番茄炒蛋', 'meal')
        for index in range(8):
            self.send('查看菜谱：紫菜蛋花汤' if index == 7 else '显示总览', 'history-' + str(index))
        self.profile.close(); self.store.close()
        self.store = KitchenStore(self.path)
        self.profile = ProfileStore(self.path)
        self.agent = CookingAgent(self.store, self.profile, self.model)
        self.model.result = {'summary': '', 'actions': [], 'clarification': '要查看哪一道菜？'}
        before = self.store.snapshot()
        self.send('刚才那道菜怎么做', 'restart-followup')
        payload = self.model.payload
        self.assertEqual(len(payload['conversation']), 6)
        self.assertEqual(payload['conversation'][-1]['recipe_name'], '紫菜蛋花汤')
        self.assertEqual(payload['response'], before['response'])
        self.assertNotIn('做番茄炒蛋', [row['user_text'] for row in payload['conversation']])
        self.send('新建一顿饭', 'new-meal')
        self.send('刚才那道菜怎么做', 'new-followup')
        self.assertEqual([row['user_text'] for row in self.model.payload['conversation']], ['新建一顿饭'])
        self.assertTrue(all(row['recipe_name'] is None for row in self.model.payload['conversation']))

    def test_profile_requires_explicit_memory_intent_and_confirmation(self):
        self.model.result = plan({'op': 'profile.update', 'changes': {'burners': 1}})
        with self.assertRaises(InvalidPlan):
            self.send('今晚只有一个炉头')
        pending = self.send('以后记住我家只有一个炉头', 'remember')
        self.assertEqual(self.profile.snapshot()['values'], {})
        self.decide(pending)
        self.assertEqual(self.profile.snapshot()['values']['burners'], 1)
        self.assertEqual(self.store.snapshot()['meal']['burners'], 2)
        new = self.send('新建一顿饭', 'new')
        self.assertEqual(new['meal']['burners'], 1)

    def test_contextual_completion_is_bound_to_actual_step_and_bypasses_model(self):
        self.send('做辣椒炒肉', 'meal')
        blocked = self.send('切好了', 'blocked-cut')
        self.assertEqual(blocked['current_step']['id'], '0-prep')
        self.assertEqual(blocked['response']['kind'], 'clarification')
        self.send('完成这一步', 'prep')
        self.assertEqual(self.send('切好了', 'cut-pepper')['current_step']['id'], '0-cut_meat')
        self.assertEqual(self.send('切好了', 'cut-meat')['current_step']['id'], '0-oil')
        self.assertEqual(self.send('油放好了', 'oil')['ingredient_confirmations'][0]['name'], '食用油')
        self.assertEqual(self.model.calls, 0)
        self.assertEqual(self.send('刚才放生抽了吗', 'ingredient-question')['response']['kind'], 'recall')
        self.assertEqual(self.model.calls, 0)

    def test_model_payload_contains_versioned_recipe_and_confirmed_amounts(self):
        self.send('做辣椒炒肉', 'meal')
        for index in range(4):
            self.send('完成这一步', f'complete-{index}')
        self.model.result = {'summary': '', 'actions': [], 'clarification': '你要查看哪个用量？'}
        self.send('刚才那个放了多少', 'model-context')
        payload = self.model.payload
        self.assertEqual(payload['recipe_version'], 2)
        self.assertEqual(len(payload['recipe_specs']['辣椒炒肉']['steps']), 8)
        self.assertEqual(payload['current_step']['guidance']['stage'], 'pepper')
        self.assertEqual(payload['ingredient_confirmations'][0]['quantity'], 15)

    def test_forget_removes_active_preference_and_stale_profile_rejected(self):
        self.profile.update({'burners': 1}, '用户确认', expected_revision=0)
        self.model.result = plan({'op': 'profile.forget', 'keys': ['burners']})
        pending = self.send('忘记我家的灶台数量')
        self.profile.update({'burners': 2}, '其他已确认修改', expected_revision=1)
        with self.assertRaises(ConflictError):
            self.decide(pending)
        self.assertEqual(self.profile.snapshot()['values']['burners'], 2)

    def test_model_retry_after_restart_uses_persisted_response(self):
        pending = self.send('今晚三位，一个炉头，提前二十分钟')
        again = CookingAgent(self.store, self.profile, self.model).process('今晚三位，一个炉头，提前二十分钟', 'text', 0, 'input')
        self.assertEqual(pending, again)
        self.assertEqual(self.model.calls, 1)

    def test_old_model_result_cannot_overwrite_new_input(self):
        started, release = threading.Event(), threading.Event()
        original = self.model.interpret
        def slow(payload):
            started.set(); release.wait(2)
            return original(payload)
        self.model.interpret = slow
        errors = []
        def run():
            try: self.send('今晚三位，一个炉头，提前二十分钟')
            except Exception as error: errors.append(error)
        worker = threading.Thread(target=run); worker.start(); self.assertTrue(started.wait(1))
        self.send('显示总览', 'newer')
        release.set(); worker.join(2)
        self.assertIsInstance(errors[0], ConflictError)
        self.assertIsNone(self.store.snapshot()['proposal'])

    def test_malformed_model_output_never_mutates_state(self):
        self.model.result = plan({'op': 'shell.exec', 'command': 'anything'})
        before = self.store.snapshot()
        with self.assertRaises(InvalidPlan): self.send('帮我安排一下')
        self.assertEqual(self.store.snapshot(), before)

    def test_model_clarification_has_no_confirmable_actions(self):
        self.model.result = {'summary': '需要确认', 'actions': [], 'clarification': '你是要查看菜谱，还是开始做饭？'}
        result = self.send('就那样弄一下')
        self.assertEqual(result['status'], 'confirm')
        self.assertIsNone(result['proposal'])
        self.assertEqual(result['response']['kind'], 'clarification')

    def test_mixed_profile_and_meal_plan_is_rejected(self):
        self.model.result = plan({'op': 'profile.update', 'changes': {'burners': 1}}, {'op': 'meal.update', 'servings': 3})
        with self.assertRaises(InvalidPlan): self.send('记住一个灶今晚三个人')

    def test_bool_unknown_fields_and_false_completion_question_rejected(self):
        for data, text in [(plan({'op':'meal.update','servings':True}), '改人数'),
                           (plan({'op':'layout.set','layout':'focus','url':'x'}), '聚焦'),
                           (dict(plan({'op':'layout.set','layout':'focus'}), extra='x'), '聚焦')]:
            with self.subTest(data=data):
                with self.assertRaises(InvalidPlan): validate_plan(data, self.store.snapshot(), self.profile.snapshot(), text)
        self.store.command('做番茄炒蛋')
        current=self.store.snapshot()
        with self.assertRaises(InvalidPlan):
            validate_plan(plan({'op':'step.complete','step_id':current['current_step']['id']}),current,self.profile.snapshot(),'这一步是不是完成了？')

    def test_profile_confirmation_rolls_back_if_kitchen_commit_fails(self):
        self.model.result = plan({'op': 'profile.update', 'changes': {'burners': 1}})
        pending = self.send('以后记住只有一个炉头')
        profile_before = self.profile.snapshot()
        with patch.object(self.store, '_write', side_effect=RuntimeError('disk failure')):
            with self.assertRaises(RuntimeError):
                self.decide(pending)
        self.assertEqual(self.profile.snapshot(), profile_before)
        self.assertEqual(self.store.snapshot(), pending)
        result = self.decide(pending)
        self.assertEqual(self.profile.snapshot()['revision'], profile_before['revision'] + 1)
        self.assertIsNone(result['proposal'])

    def test_profile_forget_rolls_back_if_kitchen_commit_fails(self):
        self.profile.update({'burners': 1}, '已经确认')
        self.model.result = plan({'op': 'profile.forget', 'keys': ['burners']})
        pending = self.send('忘记灶台偏好')
        profile_before = self.profile.snapshot()
        with patch.object(self.store, '_write', side_effect=RuntimeError('disk failure')):
            with self.assertRaises(RuntimeError):
                self.decide(pending)
        self.assertEqual(self.profile.snapshot(), profile_before)

    def test_undo_then_complete_cannot_confirm_a_different_step(self):
        self.store.command('做番茄炒蛋')
        self.store.command('完成这一步')
        current = self.store.snapshot()
        self.model.result = plan({'op': 'step.undo'}, {'op': 'step.complete', 'step_id': current['current_step']['id']})
        with self.assertRaises(InvalidPlan):
            self.send('撤销上一步然后确认现在这一步')
        self.assertEqual(self.store.snapshot(), current)

    def test_impossible_timer_batch_is_rejected_before_publication(self):
        self.store.command('计时10秒')
        self.model.result = plan({'op': 'timer.start', 'seconds': 20}, {'op': 'timer.start', 'seconds': 30})
        before = self.store.snapshot()
        with self.assertRaises(InvalidPlan):
            self.send('再帮我开两个计时')
        self.assertEqual(self.store.snapshot(), before)

    def test_confirmation_replay_is_bound_to_its_original_proposal(self):
        pending = self.send('今晚三个客人')
        self.agent.decide(pending['proposal']['id'], 'confirm', pending['revision'], 'confirm-id', text='确认')
        later = self.send('今晚改四个客人', 'later')
        with self.assertRaises(ConflictError):
            self.agent.decide(later['proposal']['id'], 'confirm', later['revision'], 'confirm-id', text='确认')
        self.assertEqual(self.store.snapshot(), later)

    def test_profile_confirmation_replay_after_full_store_restart(self):
        self.model.result = plan({'op': 'profile.update', 'changes': {'burners': 1}})
        pending = self.send('以后记住一个炉头')
        confirmed = self.decide(pending)
        original_profile = self.profile.snapshot()
        self.profile.close()
        self.store.close()
        self.store = KitchenStore(self.path)
        self.profile = ProfileStore(self.path)
        self.agent = CookingAgent(self.store, self.profile, self.model)
        self.assertEqual(self.decide(pending), confirmed)
        self.assertEqual(self.profile.snapshot(), original_profile)

    def test_profile_change_between_snapshot_and_commit_rejects_confirmation(self):
        self.model.result = plan({'op': 'profile.update', 'changes': {'burners': 1}})
        pending = self.send('以后记住一个炉头')
        transaction = self.store._plan_transaction
        def concurrent_update(*args, **kwargs):
            self.profile.update({'burners': 4}, '另一条已确认的修改', expected_revision=0)
            return transaction(*args, **kwargs)
        with patch.object(self.store, '_plan_transaction', side_effect=concurrent_update):
            with self.assertRaises(ConflictError):
                self.decide(pending)
        self.assertEqual(self.profile.snapshot()['values']['burners'], 4)
        self.assertEqual(self.store.snapshot(), pending)

    def test_timer_expiry_during_profile_confirmation_never_saves_preference(self):
        now = [1800000000.0]
        self.store.clock = lambda: now[0]
        self.store.command('计时1秒')
        self.model.result = plan({'op': 'profile.update', 'changes': {'burners': 1}})
        pending = self.send('以后记住一个炉头')
        transaction = self.store._plan_transaction
        def expire(*args, **kwargs):
            now[0] += 2
            return transaction(*args, **kwargs)
        with patch.object(self.store, '_plan_transaction', side_effect=expire):
            with self.assertRaises(ConflictError):
                self.decide(pending)
        self.assertEqual(self.profile.snapshot()['values'], {})
        self.assertIsNone(self.store.snapshot()['proposal'])


if __name__ == '__main__': unittest.main()
