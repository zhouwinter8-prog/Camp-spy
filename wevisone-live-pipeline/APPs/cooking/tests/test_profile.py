import concurrent.futures
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from cooking.profile import ProfileRevisionConflict, ProfileStore


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, 'kitchen.db')
        self.now = 1800000000.0
        self.store = ProfileStore(self.path, clock=lambda: self.now)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_empty_profile_has_no_invented_preferences(self):
        self.assertEqual(self.store.snapshot(), {
            'revision': 0, 'values': {}, 'facts': [], 'updated_at': None,
        })

    def test_confirmed_update_returns_evidence_and_persists_after_reopen(self):
        changes = {'burners': 1, 'default_servings': 3,
                   'disliked_ingredients': ['香菜', '芹菜'], 'preferred_deadline': '19:30'}
        state = self.store.update(changes, '记住这些厨房偏好', source='audio', expected_revision=0)
        self.assertEqual(state['revision'], 1)
        self.assertEqual(state['values'], changes)
        self.assertEqual(state['updated_at'], self.now)
        self.assertEqual({fact['key'] for fact in state['facts']}, set(changes))
        for fact in state['facts']:
            self.assertEqual(fact, dict(key=fact['key'], value=changes[fact['key']],
                                      source_text='记住这些厨房偏好', source='audio', confirmed_at=self.now))
        self.store.close()
        self.store = ProfileStore(self.path, clock=lambda: self.now)
        self.assertEqual(self.store.snapshot(), state)

    def test_update_replaces_only_changed_fact_and_returns_detached_values(self):
        original = self.store.update({'burners': 2, 'default_servings': 3}, '初始偏好')
        self.now += 10
        state = self.store.update({'burners': 1}, '以后一个灶', expected_revision=1)
        self.assertEqual(state['revision'], 2)
        self.assertEqual(state['values'], {'burners': 1, 'default_servings': 3})
        servings = next(f for f in state['facts'] if f['key'] == 'default_servings')
        self.assertEqual(servings, next(f for f in original['facts'] if f['key'] == 'default_servings'))
        state['values']['burners'] = 4
        state['facts'][0]['value'] = 'mutated'
        self.assertEqual(self.store.snapshot()['values']['burners'], 1)

    def test_forget_removes_current_fact_and_value_and_survives_restart(self):
        self.store.update({'disliked_ingredients': ['不再保存的香料']}, '我不喜欢不再保存的香料')
        self.store.update({'burners': 2}, '有两个灶')
        self.now += 5
        state = self.store.forget(['disliked_ingredients'], '忘记食材偏好', expected_revision=2)
        self.assertEqual(state['revision'], 3)
        self.assertEqual(state['updated_at'], self.now)
        self.assertEqual(state['values'], {'burners': 2})
        self.assertEqual([f['key'] for f in state['facts']], ['burners'])
        rows = '\n'.join(self.store.db.iterdump())
        self.assertNotIn('不再保存的香料', rows)
        self.store.close()
        self.store = ProfileStore(self.path, clock=lambda: self.now)
        self.assertEqual(self.store.snapshot(), state)

    def test_stale_update_and_forget_leave_profile_unchanged(self):
        state = self.store.update({'burners': 1}, '一个灶', expected_revision=0)
        for action in (lambda: self.store.update({'burners': 4}, '四个灶', expected_revision=0),
                       lambda: self.store.forget(['burners'], '忘记灶台', expected_revision=0)):
            with self.assertRaises(ProfileRevisionConflict) as error:
                action()
            self.assertEqual(error.exception.expected_revision, 0)
            self.assertEqual(error.exception.current_revision, 1)
            self.assertEqual(self.store.snapshot(), state)

    def test_invalid_changes_are_rejected_atomically(self):
        state = self.store.update({'burners': 2}, '两个灶')
        invalid_values = {
            'burners': [True, 0, 5, 1.0, '2', None],
            'default_servings': [False, 0, 13, 2.0, '3', None],
            'disliked_ingredients': ['香菜', None, ['香菜', '香菜'], [''], [' '], [1],
                                    ['a' * 31], [str(i) for i in range(11)]],
            'preferred_deadline': ['7:30', '24:00', '19:60', ' 19:30', '19:30\n', 1930, None],
            'unknown': [1],
        }
        for key, values in invalid_values.items():
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    self.store.update({'default_servings': 3, key: value}, 'invalid mixed update')
                self.assertEqual(self.store.snapshot(), state)

    def test_input_shapes_and_evidence_are_strict(self):
        for changes in (None, [], {}, [('burners', 2)]):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.store.update(changes, '确认')
        for evidence in ('', ' ', None, 7, 'x' * 1001):
            with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                self.store.update({'burners': 1}, evidence)
        for source in ('', ' ', None, 7, 'x' * 81):
            with self.subTest(source=source), self.assertRaises(ValueError):
                self.store.update({'burners': 1}, '确认', source=source)
        for revision in (True, -1, '0', 0.0):
            with self.subTest(revision=revision), self.assertRaises(ValueError):
                self.store.update({'burners': 1}, '确认', expected_revision=revision)
        self.assertEqual(self.store.snapshot()['revision'], 0)

    def test_forget_rejects_invalid_or_mixed_keys_atomically(self):
        state = self.store.update({'burners': 1}, '一个灶')
        for keys in (None, 'burners', [], ['burners', 'unknown'], ['burners', 'burners'], [1]):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                self.store.forget(keys, '忘记')
            self.assertEqual(self.store.snapshot(), state)
        with self.assertRaises(ValueError):
            self.store.forget(['burners'], '')
        with self.assertRaises(ValueError):
            self.store.forget(['burners'], '忘记', expected_revision=True)
        self.assertEqual(self.store.snapshot(), state)

    def test_empty_dislikes_and_boundary_values_are_valid(self):
        for changes in ({'burners': 4, 'default_servings': 12, 'preferred_deadline': '23:59'},
                        {'burners': 1, 'default_servings': 1, 'preferred_deadline': '00:00',
                         'disliked_ingredients': []},
                        {'disliked_ingredients': ['a' * 30] + [str(i) for i in range(9)]}):
            self.assertTrue(self.store.update(changes, '确认')['revision'])

    def test_profile_and_kitchen_can_share_database_without_clobbering(self):
        from cooking.engine import KitchenStore
        kitchen = KitchenStore(self.path, clock=lambda: self.now)
        try:
            before = kitchen.snapshot()
            profile = self.store.update({'burners': 1}, '只有一个灶')
            self.assertEqual(kitchen.snapshot(), before)
            kitchen.command('计时三分钟')
            self.assertEqual(self.store.snapshot(), profile)
        finally:
            kitchen.close()

    def test_concurrent_connections_cannot_clobber_same_revision(self):
        other = ProfileStore(self.path, clock=lambda: self.now)
        barrier = threading.Barrier(2)

        def write(store, burners):
            barrier.wait()
            try:
                return store.update({'burners': burners}, f'{burners}个灶', expected_revision=0)
            except ProfileRevisionConflict:
                return None

        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                tasks = [pool.submit(write, self.store, 1), pool.submit(write, other, 4)]
                results = [task.result(timeout=5) for task in tasks]
            self.assertEqual(sum(item is not None for item in results), 1)
            self.assertEqual(self.store.snapshot()['revision'], 1)
            self.assertEqual(self.store.snapshot(), other.snapshot())
        finally:
            other.close()


if __name__ == '__main__':
    unittest.main()
