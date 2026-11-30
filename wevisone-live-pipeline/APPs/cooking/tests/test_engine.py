import os
import tempfile
import unittest
import sys
from pathlib import Path

# Windows embedded Python omits the working directory from sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from cooking.engine import KitchenStore, ConflictError


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, 'kitchen.db')
        self.now = 1800000000.0
        self.store = KitchenStore(self.path, clock=lambda: self.now)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def meal(self):
        return self.store.command('今晚两个人，七点开饭，做番茄炒蛋和紫菜蛋花汤', source='audio')

    def test_cross_mode_correction_preserves_meal(self):
        old = self.meal()
        new = self.store.command('改成三个人，只有一个灶', source='text')
        self.assertEqual(new['meal']['servings'], 3)
        self.assertEqual(new['meal']['burners'], 1)
        self.assertEqual(new['meal']['dishes'], old['meal']['dishes'])
        self.assertEqual(new['meal']['deadline'], '19:00')
        self.assertGreater(new['schedule']['duration_s'], old['schedule']['duration_s'])
        self.assertEqual(new['last_command']['source'], 'text')

    def test_stale_command_cannot_overwrite_correction(self):
        old = self.meal()
        new = self.store.command('改成三个人')
        with self.assertRaises(ConflictError):
            self.store.command('改成四个人', base_revision=old['revision'])
        self.assertEqual(self.store.snapshot(), new)

    def test_request_id_retries_once_and_rejects_reuse(self):
        first = self.store.command('计时三分钟', request_id='r1')
        again = self.store.command('计时三分钟', request_id='r1', base_revision=0)
        self.assertEqual(first, again)
        with self.assertRaises(ConflictError):
            self.store.command('计时五分钟', request_id='r1')
        self.assertEqual(len(self.store.snapshot()['timers']), 1)

    def test_expired_timer_does_not_confirm_food(self):
        meal = self.meal()
        self.store.command('计时三分钟')
        self.now += 181
        state = self.store.snapshot()
        self.assertEqual(state['timers'][0]['status'], 'elapsed')
        self.assertEqual(state['current_step']['id'], meal['current_step']['id'])
        self.assertFalse(any(s['status'] == 'done' for s in state['steps']))
        self.assertIn('检查', state['message'])

    def test_cancel_timer_persists(self):
        self.store.command('计时三分钟')
        result = self.store.command('取消计时')
        self.assertEqual(result['timers'][0]['status'], 'cancelled')
        self.now += 300
        self.assertEqual(self.store.snapshot()['timers'][0]['status'], 'cancelled')

    def test_confirmed_history_survives_restart_and_undo(self):
        meal = self.meal()
        title = meal['current_step']['title']
        self.store.command('完成这一步', source='audio')
        self.store.close()
        self.store = KitchenStore(self.path, clock=lambda: self.now)
        recalled = self.store.command('刚才做到哪了')
        self.assertIn(title, recalled['message'])
        self.assertTrue(any(m['source'] == 'audio' and title in m['text'] for m in recalled['memory']))
        undone = self.store.command('不对，上一步没完成')
        self.assertEqual(undone['current_step']['title'], title)
        self.assertFalse(any(s['status'] == 'done' for s in undone['steps']))
        self.assertIn('撤销', self.store.command('刚才做到哪了')['message'])

    def test_one_burner_never_overlaps_and_dependencies_hold(self):
        self.meal()
        state = self.store.command('只有一个灶')
        burner_steps = sorted((s for s in state['steps'] if s['resource'] == 'burner'), key=lambda s: s['scheduled_start_s'])
        for left, right in zip(burner_steps, burner_steps[1:]):
            self.assertLessEqual(left['scheduled_end_s'], right['scheduled_start_s'])
        lookup = {s['id']: s for s in state['steps']}
        for step in state['steps']:
            for dependency in step['dependencies']:
                self.assertLessEqual(lookup[dependency]['scheduled_end_s'], step['scheduled_start_s'])

    def test_deadline_and_ingredients_are_recalculated(self):
        a = self.meal()
        b = self.store.command('改成四个人，八点开饭')
        self.assertEqual(b['meal']['deadline'], '20:00')
        self.assertNotEqual(a['schedule']['deadline_at'], b['schedule']['deadline_at'])
        self.assertEqual(b['ingredients'][0]['quantity'], a['ingredients'][0]['quantity'] * 2)

    def test_unknown_or_partial_request_does_not_apply(self):
        before = self.meal()
        for text in ['做红烧肉', '改成三个人，再加红烧肉', '不要改成三个人', '完成全部步骤', '改成零个人']:
            state = self.store.command(text)
            self.assertIn(state['status'], ['confirm', 'error'])
            self.assertEqual(state['meal'], before['meal'])
            self.assertEqual(state['steps'], before['steps'])

    def test_layout_and_recall_without_evidence(self):
        self.meal()
        self.assertIn('尚未', self.store.command('刚才做到哪了')['message'])
        self.assertEqual(self.store.command('专注模式')['layout'], 'focus')
        self.assertEqual(self.store.command('总览模式')['layout'], 'overview')

    def test_question_is_not_a_confirmation(self):
        state = self.meal()
        result = self.store.command('完成这一步？')
        self.assertEqual(result['status'], 'confirm')
        self.assertEqual(result['steps'], state['steps'])

    def test_two_connections_reject_stale_writes(self):
        other = KitchenStore(self.path, clock=lambda: self.now)
        try:
            revision = other.snapshot()['revision']
            self.meal()
            with self.assertRaises(ConflictError):
                other.command('改成三个人', base_revision=revision)
            self.assertEqual(other.snapshot(), self.store.snapshot())
        finally:
            other.close()

    def test_ambiguous_timer_cancel_leaves_both_running(self):
        self.store.command('计时三分钟')
        self.store.command('计时五分钟')
        result = self.store.command('取消计时')
        self.assertEqual(result['status'], 'confirm')
        self.assertTrue(all(t['status'] == 'running' for t in result['timers']))
        result = self.store.command('取消计时timer-1')
        self.assertEqual([t['status'] for t in result['timers']], ['cancelled', 'running'])

    def test_display_aliases_and_start_preserve_existing_conditions(self):
        meal = self.meal()
        for text in ['只显示当前步骤', '只显示当前步骤和计时器']:
            self.assertEqual(self.store.command(text)['layout'], 'focus')
        self.assertEqual(self.store.command('显示总览')['layout'], 'overview')
        state = self.store.command('开始做饭')
        self.assertEqual(state['meal'], meal['meal'])
        self.assertEqual(state['current_step']['id'], meal['current_step']['id'])
        self.assertEqual(state['status'], 'done')

    def test_explicit_new_meal_resets_progress_but_retains_history(self):
        self.meal()
        self.store.command('这一步完成了')
        self.store.command('计时10秒')
        state = self.store.command('新建一顿饭')
        self.assertEqual(state['meal']['dishes'], [])
        self.assertIsNone(state['current_step'])
        self.assertEqual(state['timers'][0]['status'], 'cancelled')
        self.assertTrue(any('用户确认完成' in m['text'] for m in state['memory']))
        self.meal()
        state = self.store.command('刚才做到哪了')
        self.assertIn('尚未', state['message'])

    def test_request_id_idempotence_survives_restart(self):
        state = self.store.command('计时10秒', request_id='persistent')
        self.store.close()
        self.store = KitchenStore(self.path, clock=lambda: self.now)
        self.assertEqual(self.store.command('计时10秒', request_id='persistent'), state)
        self.assertEqual(len(self.store.snapshot()['timers']), 1)

    def test_past_deadline_reports_infeasible(self):
        self.meal()
        state = self.store.command('00:00开饭')
        self.assertFalse(state['schedule']['feasible'])
        self.assertTrue(any('无法赶上' in c for c in state['constraints']))

    def test_next_step_question_does_not_imply_food_confirmation(self):
        state = self.meal()
        result = self.store.command('下一步')
        self.assertEqual(result['steps'], state['steps'])

    def test_traditional_width_normalization_keeps_original_evidence(self):
        transcript = '今晚兩個人，７點開飯，做番茄炒蛋和紫菜蛋花湯。'
        state = self.store.command(transcript, source='audio')
        self.assertEqual(state['status'], 'done')
        self.assertEqual(state['meal']['dishes'], ['番茄炒蛋', '紫菜蛋花汤'])
        self.assertEqual(state['meal']['deadline'], '19:00')
        self.assertEqual(state['last_command']['text'], transcript)
        state = self.store.command('只有一個灶。', source='audio')
        self.assertEqual(state['meal']['burners'], 1)
        self.assertEqual(self.store.command('專注模式')['layout'], 'focus')
        self.assertEqual(self.store.command('顯示總覽')['layout'], 'overview')
        self.assertEqual(self.store.command('計時１０秒。')['timers'][0]['status'], 'running')

    def test_misrecognized_ingredient_never_changes_partial_meal(self):
        before = self.store.snapshot()
        transcript = '今晚兩個人,7點開飯,做番茄炒蛋和子菜蛋花湯。'
        state = self.store.command(transcript, source='audio')
        self.assertEqual(state['status'], 'confirm')
        self.assertEqual(state['meal'], before['meal'])
        self.assertEqual(state['steps'], before['steps'])
        self.assertEqual(state['last_command']['text'], transcript)

    def test_late_validation_failure_discards_all_candidate_changes(self):
        from unittest.mock import patch
        before = self.meal()
        with patch('cooking.engine._schedule', side_effect=ValueError('测试：排程校验失败')):
            result = self.store.command('改成三个人')
        self.assertEqual(result['status'], 'confirm')
        for key in ['meal', 'steps', 'memory', 'confirmations', 'schedule', 'timers']:
            self.assertEqual(result[key], before[key])
        self.assertEqual(self.store.snapshot(), result)

    def test_two_unacknowledged_timers_limit_and_replacement_visible(self):
        self.meal()
        self.store.command('计时10秒')
        self.store.command('计时60秒')
        self.now += 11
        before = self.store.snapshot()
        self.assertEqual(before['timers'][0]['status'], 'elapsed')
        rejected = self.store.command('计时20秒')
        self.assertEqual(rejected['status'], 'confirm')
        self.assertEqual(rejected['timers'], before['timers'])
        self.assertEqual(rejected['steps'], before['steps'])
        self.assertIn('取消计时timer-1', rejected['message'])
        self.store.command('取消计时timer-1')
        accepted = self.store.command('计时20秒')
        self.assertEqual(accepted['status'], 'done')
        visible = [t for t in accepted['timers'] if t['status'] != 'cancelled'][:2]
        self.assertEqual([t['id'] for t in visible], ['timer-2', 'timer-3'])

    def test_recall_response_survives_later_condition_history_and_resets(self):
        first = self.meal()['current_step']['title']
        self.store.command('完成这一步')
        self.store.command('改成三个人')
        state = self.store.command('刚才做到哪了')
        self.assertEqual(state.get('response', {}).get('kind'), 'recall')
        self.assertIn(first, state['response']['text'])
        self.assertEqual(state['response']['text'], state['message'])
        self.assertIsNone(self.store.command('专注模式')['response'])
        self.store.command('刚才做到哪了')
        self.assertIsNone(self.store.command('说一个笑话')['response'])


if __name__ == '__main__':
    unittest.main()
