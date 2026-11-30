"""Versioned step instructions and explicit ingredient evidence, using isolated DBs."""
import copy
import tempfile
import unittest
from pathlib import Path

from cooking.engine import KitchenStore


class StepGuidanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'steps.sqlite'
        self.now = 1800000000.0
        self.store = KitchenStore(self.path, clock=lambda: self.now)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def start(self, servings=2):
        return self.store.command(f'{servings}个人，做辣椒炒肉')

    def advance_to(self, stage):
        while self.store.snapshot()['current_step']['id'] != '0-' + stage:
            self.store.command('完成这一步')
        return self.store.snapshot()

    def test_new_recipe_has_eight_specific_steps_with_scaled_operands(self):
        state = self.start(4)
        stages = ['prep', 'cut_pepper', 'cut_meat', 'oil', 'pepper', 'meat', 'season', 'finish']
        self.assertEqual(state['recipe_version'], 2)
        self.assertEqual([step['id'] for step in state['steps']], ['0-' + key for key in stages])
        for stage in stages:
            current = self.store.snapshot()['current_step']
            self.assertEqual(current['dish'], '辣椒炒肉')
            self.assertEqual(current['guidance']['stage'], stage)
            self.assertTrue(current['guidance']['label'])
            self.assertTrue(current['guidance']['speech_hint'])
            self.assertTrue(current['title'])
            self.store.command('完成这一步')
        final = self.store.snapshot()
        self.assertIsNone(final['current_step'])
        self.assertEqual(len(final['confirmations']), 8)
        oil = next(step for step in state['steps'] if step['id'] == '0-oil')['guidance']
        self.assertEqual(oil['ingredients'], [{'name': '食用油', 'quantity': 30, 'unit': '毫升'}])
        cut_meat = next(step for step in state['steps'] if step['id'] == '0-cut_meat')['guidance']
        self.assertEqual(cut_meat['ingredients'], [{'name': '猪肉', 'quantity': 500, 'unit': '克'}])
        season = next(step for step in state['steps'] if step['id'] == '0-season')['guidance']
        self.assertIn({'name': '生抽', 'quantity': 20, 'unit': '毫升'}, season['ingredients'])

    def test_contextual_phrases_only_confirm_matching_v2_stages(self):
        self.start()
        for phrase in ['切好了', '油放好了', '生抽放好了', '调料放好了', '放好了']:
            before = self.store.snapshot()
            blocked = self.store.command(phrase, source='audio')
            self.assertEqual(blocked['steps'], before['steps'])
            self.assertEqual(blocked['status'], 'confirm')
            self.assertEqual(blocked['response']['kind'], 'clarification')
        self.store.command('完成这一步')
        self.assertEqual(self.store.command('切好了')['current_step']['id'], '0-cut_meat')
        self.assertEqual(self.store.command('切好了')['current_step']['id'], '0-oil')
        self.assertEqual(self.store.command('油放好了')['current_step']['id'], '0-pepper')
        self.store.command('完成这一步'); self.store.command('完成这一步')
        self.assertEqual(self.store.command('生抽放好了')['current_step']['id'], '0-finish')
        before = self.store.snapshot()
        self.assertEqual(self.store.command('切好了')['steps'], before['steps'])

    def test_questions_never_confirm_and_ingredient_recall_uses_active_evidence(self):
        self.start(); self.advance_to('oil')
        for question in ['放了吗', '油放了吗', '生抽放了吗', '切好了吗', '油放好了？']:
            before = self.store.snapshot()
            state = self.store.command(question)
            self.assertEqual(state['steps'], before['steps'])
            self.assertEqual(state['ingredient_confirmations'], [])
        self.store.command('油放好了', source='audio')
        self.advance_to('season')
        missing = self.store.command('刚才放生抽了吗')
        self.assertIn('尚未记录', missing['message'])
        self.assertEqual(missing['response']['kind'], 'recall')
        self.store.command('生抽放好了', source='audio')
        confirmed = self.store.command('刚才放生抽了吗')
        self.assertIn('生抽10', confirmed['message'])
        self.assertIn('已确认', confirmed['message'])
        for question in ['刚才放生抽了吗？', '生抽放了吗?']:
            answer = self.store.command(question)
            self.assertEqual(answer['response']['kind'], 'recall')
            self.assertIn('生抽10', answer['message'])
            self.assertEqual(answer['confirmations'], confirmed['confirmations'])
        self.store.command('撤销上一步')
        self.assertIn('尚未记录', self.store.command('刚才放生抽了吗')['message'])

    def test_confirmed_amounts_persist_across_servings_change_restart_and_undo(self):
        self.start(); self.advance_to('oil')
        oil = self.store.command('放好了', source='audio', request_id='oil-confirm')
        entry = oil['ingredient_confirmations'][0]
        self.assertEqual(entry, dict(step_id='0-oil', dish='辣椒炒肉', name='食用油', quantity=15,
                                     unit='毫升', source='audio', at=self.now))
        self.assertEqual(self.store.command('放好了', source='audio', request_id='oil-confirm'), oil)
        resized = self.store.command('改成四个人')
        self.assertEqual(resized['ingredient_confirmations'], [entry])
        old_oil = next(step for step in resized['steps'] if step['id'] == '0-oil')
        self.assertEqual(old_oil['guidance']['ingredients'][0]['quantity'], 15)
        season = next(step for step in resized['steps'] if step['id'] == '0-season')
        self.assertIn({'name': '生抽', 'quantity': 20, 'unit': '毫升'}, season['guidance']['ingredients'])
        self.store.close(); self.store = KitchenStore(self.path, clock=lambda: self.now)
        self.assertEqual(self.store.snapshot()['ingredient_confirmations'], [entry])
        undone = self.store.command('撤销上一步')
        self.assertEqual(undone['current_step']['id'], '0-oil')
        self.assertEqual(undone['ingredient_confirmations'], [])
        self.assertEqual(undone['current_step']['guidance']['ingredients'][0]['quantity'], 30)
        self.assertTrue(any('用户撤销' in item['text'] for item in undone['memory']))
        self.assertTrue(any('食用油15' in item['text'] for item in undone['memory']))

    def test_season_aliases_and_undo_remove_only_the_undone_addition(self):
        self.start(); self.advance_to('oil'); self.store.command('油放好了')
        self.advance_to('season')
        for phrase in ['调料放好了', '放好了']:
            result = self.store.command(phrase)
            self.assertEqual([row['name'] for row in result['ingredient_confirmations']], ['食用油', '生抽'])
            self.assertEqual(result['ingredient_confirmations'][-1]['quantity'], 10)
            undone = self.store.command('撤销上一步')
            self.assertEqual([row['name'] for row in undone['ingredient_confirmations']], ['食用油'])
        fresh = self.store.command('新建一顿饭')
        self.assertEqual(fresh['ingredient_confirmations'], [])
        self.assertEqual(fresh['recipe_version'], 2)

    def test_contextual_phrase_cannot_advance_other_dish_or_read_only_preview(self):
        self.store.command('做番茄炒蛋')
        before = self.store.snapshot()
        self.assertEqual(self.store.command('切好了')['steps'], before['steps'])
        self.store.command('新建一顿饭'); self.start(); self.advance_to('oil')
        preview = self.store.command('查看菜谱：紫菜蛋花汤')
        for phrase in ['油放好了', '放好了']:
            blocked = self.store.command(phrase)
            self.assertEqual(blocked['response']['kind'], 'recipe')
            self.assertEqual(blocked['steps'], preview['steps'])
            self.assertEqual(blocked['ingredient_confirmations'], [])
        for question in ['放了吗', '切好了吗', '刚才放生抽了吗', '油放了吗']:
            self.assertEqual(self.store.command(question)['response']['kind'], 'recipe')
            blocked = self.store.command('油放好了')
            self.assertEqual(blocked['response']['kind'], 'recipe')
            self.assertEqual(blocked['steps'], preview['steps'])
            self.assertEqual(blocked['ingredient_confirmations'], [])

    def test_legacy_state_without_version_preserves_four_steps_after_restart_and_reschedule(self):
        from cooking.engine import _initial, _schedule
        legacy = _initial()
        legacy['recipe_version'] = 1
        legacy['meal'].update(dishes=['辣椒炒肉'])
        _schedule(legacy, self.now)
        legacy['steps'][0]['status'] = 'done'; legacy['confirmations'] = ['0-prep']
        _schedule(legacy, self.now)
        legacy.pop('recipe_version'); legacy.pop('ingredient_confirmations', None)
        self.store._write(copy.deepcopy(legacy))
        self.store.close(); self.store = KitchenStore(self.path, clock=lambda: self.now)
        restored = self.store.snapshot()
        self.assertEqual(restored['recipe_version'], 1)
        self.assertEqual(restored['steps'], legacy['steps'])
        self.assertEqual(restored['confirmations'], legacy['confirmations'])
        changed = self.store.command('改成四个人')
        self.assertEqual([step['id'] for step in changed['steps']], ['0-prep', '0-pepper', '0-meat', '0-finish'])
        self.assertEqual(changed['confirmations'], ['0-prep'])
        self.assertTrue(all('guidance' not in step for step in changed['steps']))
        self.store.command('新建一顿饭')
        self.assertEqual(len(self.start()['steps']), 8)

    def test_preview_version_selects_correct_recipe_without_creating_guidance_ledger(self):
        fresh = self.store.command('查看菜谱：辣椒炒肉')
        self.assertEqual(len(fresh['response']['recipe']['steps']), 8)
        self.assertEqual(fresh['ingredient_confirmations'], [])
        self.assertEqual(fresh['steps'], [])
        current = self.store.snapshot(); current['recipe_version'] = 1; self.store._write(current)
        old = self.store.command('查看菜谱：辣椒炒肉')
        self.assertEqual(len(old['response']['recipe']['steps']), 4)


if __name__ == '__main__': unittest.main()
