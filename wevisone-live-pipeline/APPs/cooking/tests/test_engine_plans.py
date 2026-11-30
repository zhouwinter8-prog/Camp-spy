import os
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cooking.engine import ConflictError, KitchenStore


class EnginePlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, 'plans.db')
        self.now = 1800000000.0
        self.store = KitchenStore(self.path, clock=lambda: self.now)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def proposal(self, **kwargs):
        plan = dict(summary='调整人数', actions=[{'op': 'meal.update', 'servings': 3}],
                    profile_revision=0, provider='zion', model='test-model')
        return self.store.propose(plan, '我们多来一个人', source='audio', **kwargs)

    def test_published_proposal_persists_without_task_changes(self):
        before = self.store.command('做番茄炒蛋')
        state = self.proposal(base_revision=before['revision'], request_id='publish')
        for key in ['meal', 'steps', 'timers', 'confirmations', 'memory']:
            self.assertEqual(state[key], before[key])
        self.assertEqual(state['revision'], before['revision'] + 1)
        self.assertEqual(state['proposal']['base_revision'], state['revision'])
        self.assertEqual(state['proposal']['profile_revision'], 0)
        self.assertEqual(state['last_command']['source'], 'audio')
        self.store.close()
        self.store = KitchenStore(self.path, clock=lambda: self.now)
        self.assertEqual(self.store.snapshot(), state)
        self.assertEqual(self.proposal(request_id='publish'), state)

    def test_batch_failure_leaves_no_changes_or_dedup_entry(self):
        self.store.command('做番茄炒蛋')
        before = self.proposal()
        args = dict(base_revision=before['revision'], request_id='batch', proposal_id=before['proposal']['id'])
        with self.assertRaises(ValueError):
            self.store.apply_plan(['完成这一步', '计时10秒', '取消计时timer-999'], '确认', **args)
        self.assertEqual(self.store.snapshot(), before)
        result = self.store.apply_plan(['完成这一步', '计时10秒'], '确认', **args)
        self.assertEqual(len(result['confirmations']), 1)
        self.assertEqual(len(result['timers']), 1)
        self.assertEqual(result['revision'], before['revision'] + 1)
        self.assertIsNone(result['proposal'])

    def test_double_confirmation_deduplicates_but_reused_id_conflicts(self):
        self.store.command('做番茄炒蛋')
        state = self.proposal()
        args = dict(base_revision=state['revision'], request_id='confirm', proposal_id=state['proposal']['id'])
        first = self.store.apply_plan(['完成这一步', '计时10秒'], '确认', **args)
        self.assertEqual(self.store.apply_plan(['完成这一步', '计时10秒'], '确认', **args), first)
        with self.assertRaises(ConflictError):
            self.store.apply_plan(['完成这一步'], '确认', **args)
        with self.assertRaises(ConflictError):
            self.store.command('确认', request_id='confirm')
        with self.assertRaises(ConflictError):
            self.store.apply_plan(['完成这一步'], '确认', proposal_id=state['proposal']['id'])
        self.assertEqual(self.store.snapshot(), first)

    def test_old_direct_command_dedup_records_remain_replayable(self):
        first = self.store.command('计时10秒', request_id='before-upgrade')
        legacy = json.dumps(['计时10秒', 'text'], ensure_ascii=False)
        self.store.db.execute('UPDATE requests SET fingerprint=? WHERE id=?', (legacy, 'before-upgrade'))
        self.store.close()
        self.store = KitchenStore(self.path, clock=lambda: self.now)
        self.assertEqual(self.store.command('计时10秒', request_id='before-upgrade'), first)
        with self.assertRaises(ConflictError):
            self.store.apply_plan(['计时10秒'], '计时10秒', request_id='before-upgrade')

    def test_batch_confirmation_dedup_survives_restart(self):
        self.store.command('做番茄炒蛋')
        state = self.proposal()
        args = dict(base_revision=state['revision'], request_id='persist-confirm', proposal_id=state['proposal']['id'])
        first = self.store.apply_plan(['完成这一步', '计时10秒'], '确认', **args)
        self.store.close()
        self.store = KitchenStore(self.path, clock=lambda: self.now)
        self.assertEqual(self.store.apply_plan(['完成这一步', '计时10秒'], '确认', **args), first)
        self.assertEqual(len(self.store.snapshot()['confirmations']), 1)

    def test_replaced_and_directly_cleared_proposals_cannot_confirm(self):
        old = self.proposal()
        fresh = self.proposal()
        self.assertNotEqual(old['proposal']['id'], fresh['proposal']['id'])
        with self.assertRaises(ConflictError):
            self.store.apply_plan(['改成三个人'], '确认', proposal_id=old['proposal']['id'])
        state = self.store.command('专注模式')
        self.assertIsNone(state['proposal'])
        with self.assertRaises(ConflictError):
            self.store.apply_plan([], '取消', proposal_id=fresh['proposal']['id'])

    def test_timer_expiry_rejects_confirmation_without_prior_snapshot(self):
        self.store.command('计时1秒')
        state = self.proposal()
        self.now += 2
        with self.assertRaises(ConflictError):
            self.store.apply_plan(['改成三个人'], '确认', base_revision=state['revision'], proposal_id=state['proposal']['id'])
        current = self.store.snapshot()
        self.assertIsNone(current['proposal'])
        self.assertEqual(current['meal']['servings'], 2)
        self.assertEqual(current['timers'][0]['status'], 'elapsed')

    def test_empty_batch_cancels_and_preserves_original_input(self):
        state = self.proposal()
        result = self.store.apply_plan([], '不要了', source='audio', proposal_id=state['proposal']['id'],
                                       request_id='cancel', result_message='已取消方案。')
        self.assertIsNone(result['proposal'])
        self.assertEqual(result['meal'], state['meal'])
        self.assertEqual(result['message'], '已取消方案。')
        self.assertEqual(result['last_command']['text'], '不要了')
        self.assertEqual(result['last_command']['source'], 'audio')
        self.assertEqual(self.store.apply_plan([], '不要了', source='audio', proposal_id=state['proposal']['id'],
                                               request_id='cancel', result_message='已取消方案。'), result)

    def test_profile_defaults_apply_only_to_new_meals_and_are_copied(self):
        self.store.command('做番茄炒蛋')
        before = self.store.snapshot()
        values = dict(burners=1, default_servings=4, preferred_deadline='20:30')
        self.store.set_profile_defaults(values)
        values['burners'] = 3
        self.assertEqual(self.store.snapshot(), before)
        new = self.store.command('新建一顿饭')
        self.assertEqual(new['meal'], dict(servings=4, burners=1, deadline='20:30', dishes=[]))
        self.assertEqual(self.store.command('做紫菜蛋花汤')['meal']['servings'], 4)
        self.store.set_profile_defaults({})
        self.assertEqual(self.store.command('新建一顿饭')['meal']['servings'], 2)

    def test_profile_defaults_inherit_on_first_meal(self):
        self.store.set_profile_defaults(dict(default_servings=5, burners=1, preferred_deadline='21:00'))
        state = self.store.command('做番茄炒蛋')
        self.assertEqual(state['meal']['servings'], 5)
        self.assertEqual(state['meal']['burners'], 1)
        self.assertEqual(state['meal']['deadline'], '21:00')

    def test_explicit_pre_meal_conditions_override_inherited_defaults(self):
        self.store.set_profile_defaults(dict(default_servings=5, burners=1, preferred_deadline='21:00'))
        conditions = self.store.command('改成三个人，只有两个灶')
        self.assertEqual(conditions['meal']['deadline'], '21:00')
        state = self.store.command('做番茄炒蛋')
        self.assertEqual(state['meal']['servings'], 3)
        self.assertEqual(state['meal']['burners'], 2)

    def test_invalid_profile_defaults_rejected_atomically(self):
        self.store.set_profile_defaults({'burners': 1})
        for values in [{'burners': True}, {'default_servings': 13}, {'preferred_deadline': '25:00'},
                       {'burners': 3, 'arbitrary': 'value'}, {'disliked_ingredients': ['葱']}]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.store.set_profile_defaults(values)
        self.assertEqual(self.store.command('新建一顿饭')['meal']['burners'], 1)

    def test_unsupported_later_command_rolls_back_earlier_action(self):
        before = self.store.snapshot()
        with self.assertRaises(ValueError):
            self.store.apply_plan(['改成三个人', '请随意发挥'], '确认')
        self.assertEqual(self.store.snapshot(), before)

    def test_recipe_preview_answers_without_changing_active_meal(self):
        before = self.store.command('做紫菜蛋花汤')
        self.store.command('计时10秒')
        before = self.store.snapshot()
        state = self.store.apply_plan(['查看菜谱：番茄炒蛋'], '番茄炒蛋怎么做', source='audio')
        for key in ['meal', 'steps', 'timers', 'confirmations', 'memory', 'schedule']:
            self.assertEqual(state[key], before[key])
        response = state['response']
        self.assertEqual(response['kind'], 'recipe')
        self.assertEqual(response['recipe']['name'], '番茄炒蛋')
        self.assertEqual(response['recipe']['base_servings'], 2)
        self.assertTrue(response['recipe']['ingredients'])
        self.assertTrue(response['recipe']['steps'])
        self.assertIn('切番茄', response['text'])
        self.assertEqual(state['last_command']['text'], '番茄炒蛋怎么做')

    def test_preview_does_not_start_idle_meal_and_unknown_is_rejected(self):
        before = self.store.snapshot()
        state = self.store.command('查看菜谱:番茄炒蛋')
        self.assertEqual(state['meal'], before['meal'])
        self.assertEqual(state['steps'], [])
        self.assertEqual(state['response']['kind'], 'recipe')
        unknown = self.store.command('查看菜谱：未收录的菜')
        self.assertEqual(unknown['status'], 'confirm')
        with self.assertRaises(ValueError):
            self.store.apply_plan(['改成三个人', '查看菜谱：未收录的菜'], '确认')
        self.assertEqual(self.store.snapshot(), unknown)

    def test_recipe_preview_scales_ingredients_without_mutating_active_meal(self):
        before = self.store.command('四个人，做紫菜蛋花汤')
        preview = self.store.command('查看菜谱：辣椒炒肉')
        recipe = preview['response']['recipe']
        self.assertEqual(recipe['base_servings'], 2)
        self.assertEqual(recipe['servings'], 4)
        ingredients = {item['name']: item for item in recipe['ingredients']}
        self.assertEqual(ingredients['猪肉']['quantity'], 500)
        self.assertEqual(ingredients['生抽']['quantity'], 20)
        self.assertIn('4人份', preview['message'])
        for key in ['meal', 'steps', 'ingredients', 'timers', 'confirmations', 'memory', 'schedule']:
            self.assertEqual(preview[key], before[key])

    def test_preview_blocks_repeated_direct_step_commands_until_returning(self):
        self.store.command('做紫菜蛋花汤')
        self.store.command('完成这一步')
        preview = self.store.command('查看菜谱：辣椒炒肉')
        for text in ['完成这一步', '撤销上一步', '完成这一步']:
            blocked = self.store.command(text)
            self.assertEqual(blocked['status'], 'confirm')
            self.assertIn('显示总览', blocked['message'])
            self.assertEqual(blocked['response']['kind'], 'recipe')
            for key in ['meal', 'steps', 'confirmations', 'memory', 'schedule']:
                self.assertEqual(blocked[key], preview[key])
        returned = self.store.command('显示总览')
        self.assertIsNone(returned['response'])
        done = self.store.command('完成这一步')
        self.assertEqual(len(done['confirmations']), len(preview['confirmations']) + 1)

    def test_preview_blocks_batch_step_commands_atomically(self):
        self.store.command('做紫菜蛋花汤')
        self.store.command('完成这一步')
        preview = self.store.command('查看菜谱：辣椒炒肉')
        for command in ['完成这一步', '撤销上一步']:
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '显示总览'):
                self.store.apply_plan([command], '确认', request_id='blocked-' + command)
            self.assertEqual(self.store.snapshot(), preview)
            with self.assertRaisesRegex(ValueError, '显示总览'):
                self.store.apply_plan(['显示总览', command], '返回并确认')
            self.assertEqual(self.store.snapshot(), preview)

    def test_conversation_records_rejected_shortcut_instead_of_repeating_recipe(self):
        self.store.command('做番茄炒蛋', request_id='meal')
        self.store.command('查看菜谱：辣椒炒肉', request_id='preview')
        blocked = self.store.command('完成这一步', request_id='blocked')
        latest = self.store.conversation_context(blocked['meal_id'])[-1]
        self.assertEqual(latest['status'], 'confirm')
        self.assertEqual(latest['assistant_text'], blocked['message'])
        self.assertIn('显示总览', latest['assistant_text'])
        self.assertEqual(latest['recipe_name'], '辣椒炒肉')

    def test_clarification_clears_proposal_and_preserves_meal(self):
        self.store.command('做番茄炒蛋')
        before = self.proposal()
        state = self.store.clarify('你想改成几个人？', '多做一点吧', source='audio',
                                   base_revision=before['revision'], request_id='clarify')
        self.assertIsNone(state['proposal'])
        self.assertEqual(state['status'], 'confirm')
        self.assertEqual(state['response'], dict(kind='clarification', text='你想改成几个人？'))
        self.assertEqual(state['message'], '你想改成几个人？')
        self.assertEqual(state['last_command']['text'], '多做一点吧')
        self.assertEqual(state['last_command']['source'], 'audio')
        for key in ['meal', 'steps', 'timers', 'confirmations', 'memory', 'schedule']:
            self.assertEqual(state[key], before[key])
        self.assertEqual(self.store.clarify('你想改成几个人？', '多做一点吧', source='audio', request_id='clarify'), state)

    def test_replay_reads_proposal_and_confirmation_after_restart(self):
        published = self.proposal(request_id='replay-proposal')
        confirmed = self.store.apply_plan(['改成三个人'], '确认', source='audio',
                                          proposal_id=published['proposal']['id'], request_id='replay-confirm')
        self.store.close()
        self.store = KitchenStore(self.path, clock=lambda: self.now)
        self.assertEqual(self.store.replay('replay-proposal', '我们多来一个人', source='audio'), published)
        self.assertEqual(self.store.replay('replay-confirm', '确认', source='audio'), confirmed)
        self.assertIsNone(self.store.replay(None, '确认'))
        self.assertIsNone(self.store.replay('missing', '确认'))
        self.assertEqual(self.store.snapshot(), confirmed)

    def test_replay_rejects_different_source_and_text(self):
        self.proposal(request_id='replay-collision')
        with self.assertRaises(ConflictError):
            self.store.replay('replay-collision', '我们多来一个人', source='text')
        with self.assertRaises(ConflictError):
            self.store.replay('replay-collision', '另一个请求', source='audio')

    def test_replay_supports_direct_clarification_and_legacy_fingerprints(self):
        direct = self.store.command('专注模式', request_id='replay-direct')
        clarification = self.store.clarify('几个人？', '多做点', request_id='replay-question')
        self.assertEqual(self.store.replay('replay-direct', '专注模式'), direct)
        self.assertEqual(self.store.replay('replay-question', '多做点'), clarification)
        legacy = json.dumps(['专注模式', 'text'], ensure_ascii=False)
        self.store.db.execute('UPDATE requests SET fingerprint=? WHERE id=?', (legacy, 'replay-direct'))
        self.assertEqual(self.store.replay('replay-direct', '专注模式'), direct)


if __name__ == '__main__':
    unittest.main()
