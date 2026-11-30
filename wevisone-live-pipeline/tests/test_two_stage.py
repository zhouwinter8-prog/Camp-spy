import unittest
from assistant.decision.rules import TwoStage


def track(text='无类别词的新牌子',frame=1,eid='e'):
    view=dict(frame_id=frame,source_ts=float(frame),box=[10,10,150,100],confidence=.98,text=text)
    return dict(track_id='t1',entity_id=eid,kind='text',t_last=float(frame),views=[view],texts=[view],best_view=view)


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.alerts=[];self.events=[]
        self.layer=TwoStage(lambda k,v:self.events.append((k,v)),self.alerts.append)
        self.intents=[dict(id=1,rule={'categories':['奶茶店']})]

    def test_retract_category_change_and_no_confirmation(self):
        t=track();self.layer.hint(t,dict(text=t['views'][0]['text'],category='奶茶店'),self.intents)
        t['views']+=track(frame=2)['views'];t['t_last']=2
        self.layer.resolve(t,dict(canonical_name=t['views'][0]['text'],category='餐厅'),self.intents)
        self.assertEqual([a['stage'] for a in self.alerts],['hint','retract'])
        self.assertTrue(self.layer.conflicted('e'))

    def test_confirm_and_deduplicate(self):
        t=track();entity=dict(canonical_name=t['views'][0]['text'],category='奶茶店')
        self.layer.resolve(t,entity,self.intents)
        self.assertEqual([a['stage'] for a in self.alerts],['hint'])
        t['views']+=track(frame=2)['views'];t['t_last']=2
        self.layer.resolve(t,entity,self.intents);self.layer.resolve(t,entity,self.intents)
        self.assertEqual([a['stage'] for a in self.alerts],['hint','confirm'])

    def test_uncertainty_times_out_only_when_source_ends(self):
        t=track();self.layer.hint(t,dict(text=t['views'][0]['text'],category='奶茶店'),self.intents)
        self.layer.expire(99)
        self.assertEqual(self.layer.records['1:e']['outcome'],'pending')
        self.layer.expire(final=True)
        self.assertEqual(self.layer.records['1:e']['outcome'],'timeout')
        self.assertFalse(any(a['stage']=='confirm' for a in self.alerts))
