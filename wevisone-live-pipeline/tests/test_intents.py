import unittest
from assistant.intents.matching import compile_intents, entity_matches, perception_queries
from assistant.understanding.vision import normalize_reading

class Intents(unittest.TestCase):

    def test_unseen_brand_semantic_match(self):
        rule = compile_intents('想喝奶茶')[0]['rule']
        self.assertTrue(entity_matches({'category': '奶茶店', 'canonical_name': '任意新名称'}, rule))
        self.assertFalse(entity_matches({'category': '茶叶店', 'canonical_name': '任意新名称'}, rule))

    def test_multiple_intents_and_object_queries(self):
        intents = compile_intents('找药店、出口和洗手台')
        self.assertEqual({i['kind'] for i in intents}, {'药店', '出口标识', '洗手设施'})
        self.assertIn('exit sign', perception_queries(intents))

    def test_reflection_not_verified(self):
        self.assertTrue(normalize_reading(['玻璃镜像倒影'], {'category': '未知','reflection':True})['reflection'])

    def test_functional_category_without_brand(self):
        self.assertEqual(normalize_reading(['男女并排图标 ↑'], {'category': '厕所标识', 'confidence': 0.9}, kind='object')['status'], 'uncertain')
