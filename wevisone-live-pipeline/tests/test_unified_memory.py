import tempfile
import unittest
import json
from pathlib import Path
from assistant.memory.store import UnifiedMemory

def track(tid='a', source=1):
    view = dict(frame_id=int(source + 1), source_ts=source, box=[20, 20, 120, 60], text='不熟悉的店', confidence=0.9, sharpness=100, quality=100, frame_path='capture.jpg')
    return dict(track_id=tid, kind='text', t_first=source, t_last=source, status='active', first_readable=source, best_view=view, texts=[dict(text='不熟悉的店', confidence=0.9, count=1)], views=[view])

def result(tid='a', status='verified', name='陌生饮品铺'):
    return dict(track_id=tid, entity=dict(status=status, canonical_name=name, category='奶茶店', confidence=0.9, evidence={'raw': 'independent OCR + answer'}))

class MemoryTests(unittest.TestCase):

    def test_raw_vs_verified_merge_and_historical_no_future(self):
        with tempfile.TemporaryDirectory() as d:
            m = UnifiedMemory(Path(d) / 'm.sqlite', day='2026-01-01')
            t = track()
            m.save_track(t, available=10)
            self.assertEqual(m.entities_as_of(100), [])
            m.record_understanding(t, result(), t['best_view'], available=20)
            self.assertEqual(m.entities_as_of(19), [])
            later = track('b', 2)
            m.save_track(later, available=30)
            m.record_understanding(later, result('b'), later['best_view'], available=40)
            self.assertEqual(len(m.entities_as_of(50)), 1)
            self.assertEqual(m.entities_as_of(25)[0]['t_last'], 1)
            self.assertEqual(m.entities_as_of(50)[0]['t_last'], 2)
            m.close()

    def test_next_day_reopen_profile_history_and_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'm.sqlite'
            m = UnifiedMemory(path, 'd1', '2026-01-01')
            t = track()
            m.save_track(t, 10)
            m.record_understanding(t, result(), t['best_view'], 20)
            m.set_profile('drink_wish', '奶茶', at=30)
            m.close()
            m = UnifiedMemory(path, 'd2', '2026-01-02')
            m.set_profile('drink_wish', '咖啡', at=40)
            self.assertIn('奶茶', m.query('昨天想喝什么', as_of=50)['answer'])
            self.assertIn('陌生饮品铺', m.query('昨天看到什么', as_of=50)['answer'])
            m.close()

    def test_lazy_only_past_views_and_no_lazy_for_explicit_asof(self):
        with tempfile.TemporaryDirectory() as d:
            m = UnifiedMemory(Path(d) / 'm.sqlite')
            t = track()
            m.save_track(t, 10)
            calls = []
            r = m.query('看到什么', as_of=15, lazy=lambda rows: calls.extend(rows))
            self.assertEqual(calls, [])

            def lazy(rows):
                calls.extend(rows)
                m.record_understanding(t, result(), t['best_view'])
            self.assertTrue(m.query('看到什么', lazy=lazy)['evidence'])
            self.assertEqual(len(calls), 1)
            m.close()

    def test_alert_once_and_drink_sighting_not_purchase(self):
        with tempfile.TemporaryDirectory() as d:
            m = UnifiedMemory(Path(d) / 'm.sqlite')
            iid = m.add_intent(dict(kind='奶茶店', rule={'categories': ['奶茶店']}, queries=[]), '想喝奶茶')
            t = track()
            m.save_track(t)
            e = m.record_understanding(t, result(), t['best_view'])
            intent = m.pending()[0]
            self.assertTrue(m.alert_once(intent, e, 1))
            self.assertIsNone(m.alert_once(intent, e, 2))
            self.assertEqual(len(m.pending()), 1)
            m.close()
