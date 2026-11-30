import tempfile
import unittest
from pathlib import Path
from PIL import Image
from assistant.perception.tracking import Tracker, text_similarity, group_detections

class TrackingTests(unittest.TestCase):

    def test_transposed_text_is_same_track_and_better_view_is_retained(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'f.jpg'
            Image.effect_noise((960, 540), 40).convert('RGB').save(path)
            t = Tracker()
            events = []
            t.event = lambda k, p: events.append((k, p))
            for i, text in enumerate(['茶雪', '雪奈', '奈雪']):
                t.update(dict(frame_id=i, source_ts=i * 0.5, frame_path=str(path)), [dict(box=[100 + i * 2, 100, 150 + i * 4, 140], text=text, confidence=0.9)])
            self.assertEqual(len(t.tracks), 1)
            track = t.export()[0]
            self.assertEqual(track['first_readable'], 0)
            self.assertEqual(track['best_view']['source_ts'], 1)
            t.finish()
            self.assertEqual(track['status'], 'ended')
            self.assertIn('track_ended', [e[0] for e in events])

    def test_adjacent_name_fragments_group_but_separate_shops_do_not(self):
        rows = [dict(text='陌生品牌', box=[20, 20, 80, 40], confidence=0.9), dict(text='的茶', box=[30, 44, 70, 64], confidence=0.9), dict(text='隔壁', box=[300, 20, 350, 40], confidence=0.9)]
        groups = group_detections(rows)
        self.assertEqual(len(groups), 2)
        self.assertEqual(len(groups[0]['parts']), 2)

    def test_no_keyword_filter(self):
        rows = [dict(text='陌生衣店', box=[20, 20, 80, 40], confidence=0.9)]
        self.assertEqual(group_detections(rows)[0]['text'], '陌生衣店')

    def test_reappear_after_occlusion_without_new_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'f.jpg'
            Image.effect_noise((960, 540), 40).convert('RGB').save(path)
            tracker = Tracker()
            tracker.update(dict(frame_id=1, source_ts=0, frame_path=str(path)), [dict(text='陌生健身', box=[800, 80, 900, 120], confidence=0.95)])
            tracker.update(dict(frame_id=2, source_ts=2, frame_path=str(path)), [])
            tracker.update(dict(frame_id=3, source_ts=4.5, frame_path=str(path)), [dict(text='陌生健身', box=[650, 130, 780, 185], confidence=0.95)])
            self.assertEqual(len(tracker.export()), 1)

    def test_board_splits_into_contained_text_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'f.jpg'
            Image.effect_noise((960, 540), 40).convert('RGB').save(path)
            tracker = Tracker()
            tracker.update(dict(frame_id=1, source_ts=0, frame_path=str(path)), [dict(text='北区 出口', box=[100, 100, 300, 140], confidence=0.95)])
            tracker.update(dict(frame_id=2, source_ts=0.5, frame_path=str(path)), [dict(text='北区', box=[110, 101, 150, 139], confidence=0.95), dict(text='出口', box=[240, 101, 295, 139], confidence=0.95)])
            self.assertEqual(len(tracker.export()), 1)
