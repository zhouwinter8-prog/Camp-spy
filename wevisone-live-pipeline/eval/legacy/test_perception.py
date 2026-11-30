from pathlib import Path
import sys
import unittest
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from perception import analyze, tea_candidate, tea_identity

class GatedInference(unittest.TestCase):

    def run_case(self, label, answers):
        calls = []
        answers = iter(answers)

        def predict(im, task, query='', cap=192):
            calls.append((task, query))
            if task == 'ocr':
                return 'full' if len(calls) == 1 else 'crop'
            if task == 'referring':
                return 'ground'
            return next(answers)

        def parse(raw, w, h):
            return {label if raw == 'full' else '奈雪的茶' if raw == 'crop' else 'candidate': [{'type': 'box', 'coords': [20, 20, 40, 40]}]}
        result = analyze(Image.new('RGB', (200, 100)), ['restroom', 'tea'], predict, parse)
        return (result, calls)

    def test_non_restroom_ocr_skips_all_restroom_calls(self):
        result, calls = self.run_case('安全出口', [])
        self.assertEqual(calls, [('ocr', '')])
        self.assertEqual(result['description'], '')
        self.assertEqual(result['gates']['restroom'], 'ocr_negative_skip')

    def test_negative_first_answer_skips_second(self):
        result, calls = self.run_case('WC', ['不是厕所，是出口。'])
        self.assertEqual(sum((t == 'freeform' for t, q in calls)), 1)
        self.assertFalse(any((o['verified'] for o in result['observations'])))

    def test_two_positive_answers_required(self):
        result, calls = self.run_case('卫生间', ['这是公共厕所标识。', '男女厕所指示牌。'])
        self.assertEqual(sum((t == 'freeform' for t, q in calls)), 2)
        self.assertTrue(any((o.get('kind') == 'restroom' and o['verified'] for o in result['observations'])))

    def test_fuzzy_trigger_needs_fresh_readable_name(self):
        self.assertTrue(tea_candidate('茶雪'))
        self.assertIsNone(tea_identity('茶雪', '这是奈雪的茶奶茶店'))
        self.assertIsNone(tea_identity('八马茶叶', '这是一家茶叶店'))
        result, calls = self.run_case('茶雪', ['这是奈雪的茶奶茶店。'])
        self.assertTrue(any((o['text'] == '奈雪的茶' and o['verified'] for o in result['observations'])))
        self.assertFalse(any(('奈雪' in q for t, q in calls)))
if __name__ == '__main__':
    unittest.main()
