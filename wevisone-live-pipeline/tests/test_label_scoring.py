import unittest
from eval.diagnostics.normalized_scoring_archived import score_decision
from assistant.pipeline import Pipeline
from tempfile import TemporaryDirectory

class LabelScoring(unittest.TestCase):

    def test_cross_label_threshold_and_margin(self):
        self.assertEqual(score_decision({'餐厅': 0.7, '奶茶店': 0.2, '不确定': 0.1}, 0.6, 0.2)['category'], '餐厅')
        self.assertEqual(score_decision({'餐厅': 0.51, '奶茶店': 0.49}, 0.5, 0.1)['category'], '未知')
        self.assertEqual(score_decision({'不确定': 0.9, '餐厅': 0.1}, 0.5, 0.1)['category'], '未知')

    def test_label_permutation_invariant(self):
        x = {'餐厅': 0.55, '奶茶店': 0.3, '不确定': 0.15}
        self.assertEqual(score_decision(x, 0.5, 0.1), score_decision(dict(reversed(list(x.items()))), 0.5, 0.1))

    def test_object_search_has_initial_discovery_without_board(self):
        with TemporaryDirectory() as d:
            p = Pipeline(d)
            p.command('找厕所')
            from assistant.perception.ground_trigger import queue_board
            queue_board(p,dict(source_ts=0,frame_id=1,visual_change=True),0)
            self.assertEqual(len(p.ground_pending),1)
            self.assertTrue(p.ground_pending[0]['queries'])
            p.memory.close()
