import unittest
import tempfile
from pathlib import Path
from PIL import Image
from assistant.perception.board_icon import BoardPolicy, board_candidate, board_view, adjacent, icon_categories

class BoardIcons(unittest.TestCase):

    def test_intent_category_metadata(self):
        self.assertIn('厕所标识', icon_categories([{'rule': {'categories': ['厕所标识']}}]))
        self.assertFalse(icon_categories([{'rule': {'categories': ['奶茶店']}}]))

    def test_motion_rejects_unrelated_neighbor(self):

        def t(dx):
            return {'views': [{'box': [0, 0, 20, 10], 'source_ts': 0}, {'box': [dx, 0, dx + 20, 10], 'source_ts': 1}]}
        self.assertFalse(adjacent([0, 0, 40, 10], [45, 0, 85, 10], t(0), t(100)))

    def test_causal_merge_and_dedup_upgrade(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'f.jpg'
            Image.new('RGB', (300, 100), 'white').save(f)
            v = dict(frame_id=1, source_ts=1, box=[30, 30, 90, 40], text='P1 P2', sharpness=10, frame_path=str(f))
            a = dict(track_id='a', kind='text', entity_id='a', views=[v])
            b = dict(track_id='b', kind='text', views=[dict(v, box=[100, 30, 140, 40]), dict(v, source_ts=9, frame_id=9, box=[200, 30, 250, 40])])
            tracks = {'a': a, 'b': b}
            merged = board_view(a, v, tracks)
            self.assertEqual(merged['box'], [30, 30, 140, 40])
            self.assertNotIn(250, merged['box'])
            p = BoardPolicy()
            v1, bid, ask = p.prepare(a, v, tracks)
            self.assertTrue(ask)
            p.commit(bid, v1)
            self.assertFalse(p.prepare(a, v, tracks)[2])
            self.assertTrue(p.prepare(a, dict(v, sharpness=20), tracks)[2])
