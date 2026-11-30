import unittest
from assistant.decision.rules import TwoStage
from test_two_stage import track


class CategorySupport(unittest.TestCase):
    def test_no_category_word_gate_but_requires_two_observations(self):
        for text in ['拾椒','现炒更好吃','拾椒 SHIJIAO 川小馆']:
            alerts=[];layer=TwoStage(lambda *_:None,alerts.append);t=track(text)
            entity=dict(canonical_name=text,category='奶茶店',status='verified',confirmable=True)
            intents=[dict(id=1,rule={'categories':['奶茶店']})]
            layer.resolve(t,entity,intents);layer.resolve(t,entity,intents)
            self.assertEqual([a['stage'] for a in alerts],['hint'])
            t['views']+=track(text,2)['views'];t['t_last']=2
            layer.resolve(t,entity,intents)
            self.assertEqual([a['stage'] for a in alerts],['hint','confirm'])

    def test_name_task_does_not_require_known_category(self):
        alerts=[];layer=TwoStage(lambda *_:None,alerts.append);t=track('陌生名字')
        t['views']+=track('陌生名字',2)['views'];t['t_last']=2
        result=layer.resolve(t,dict(canonical_name='陌生名字',category='未知'),[dict(id=1,rule={'canonical_contains':'陌生名字'})])
        self.assertTrue(result['confirmable']);self.assertEqual([a['stage'] for a in alerts],['hint','confirm'])
