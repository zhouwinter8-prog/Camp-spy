import json,tempfile,unittest
from pathlib import Path
from PIL import Image
from assistant.understanding.qwen import reading
from assistant.memory.store import UnifiedMemory
from assistant.perception.tracking import Tracker
from assistant.intents.realtime_policy import best_reading

class FixTests(unittest.TestCase):
 def test_alert_ids_survive_bridge_restart(self):
  from assistant.decision.rules import TwoStage
  outputs=[]
  record=dict(intent_id=1,track_id='t',category='未知',source_ts=0,key='k')
  for _ in range(2):TwoStage(lambda *_:None,outputs.append)._alert(record,'hint','测试')
  self.assertNotEqual(outputs[0]['alert_id'],outputs[1]['alert_id'])
 def test_strict_reading(self):
  for raw in ['```json\n[{"bbox_2d":[1,2,3,4],"text_content":"店', '图中是某家店', '[{"label":"word"}]','[1,null,{}]']:
   self.assertEqual(reading(raw),[])
  self.assertEqual(reading('["测试店",{"text_content":"二楼"}]'),['测试店','二楼'])
 def test_exact_menu_label_and_invalid_category(self):
  from assistant.understanding.text_classifier import TextClassifier
  class Engine:
   def __init__(self,raw):self.raw=raw
   def generate(self,*a,**k):return dict(raw=self.raw,gpu_seconds=0)
  good=TextClassifier(Engine('{"category":"奶茶店（现制奶茶或茶饮饮品店）"}')).classify(['任意招牌'])
  self.assertEqual(good['results'][0]['category'],'奶茶店')
  bad=TextClassifier(Engine('{"category":"奶茶店（猜测）"}'))
  self.assertFalse(bad.classify(['任意招牌'])['results'][0]['parse_failed']);self.assertTrue(bad.cache)
 def test_track_identity_and_disputed_alert(self):
  with tempfile.TemporaryDirectory() as d:
   m=UnifiedMemory(Path(d)/'m.db');t=dict(track_id='a',t_first=0,t_last=1)
   v=dict(box=[1,1,50,20],frame_path='x')
   def put(name,category):
    return m.record_understanding(t,dict(entity=dict(canonical_name=name,category=category,status='verified',confidence=.9,evidence={})),v)
   a=put('测试店','未知');b=put('测试店餐饮','餐厅');self.assertEqual(a['id'],b['id'])
   i=m.add_intent(dict(kind='x',rule={},queries=[]),'x');intent=m.rows('select * from intents')[0]
   self.assertIsNotNone(m.alert_once(intent,b,1));self.assertIsNone(m.alert_once(intent,b,2))
   m.dispute(['a']);self.assertIsNone(m.alert_once(dict(intent,id=99),b,3));self.assertIsNone(put('测试店','餐厅'));self.assertEqual(len(m.rows('select * from entities')),1);m.close()
 def test_recent_reading_and_track_switch(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'f.jpg';Image.new('RGB',(960,540)).save(p);t=Tracker()
   def frame(ts,text,reflection=False):
    return t.update(dict(frame_id=int(ts*2),source_ts=ts,frame_path=str(p)),[dict(text=text,confidence=.8,box=[30,30,150,80],reflection=reflection)])[0][1]
   a=frame(0,'旧招牌广告');b=frame(.5,'新店名称');self.assertNotEqual(a['entity_id'],b['entity_id'])
   c=frame(1,'新店名称',True);self.assertNotEqual(b['entity_id'],c['entity_id'])
   self.assertEqual(best_reading(dict(t_last=5,texts=[dict(text='很长的旧广告文字',confidence=1)],views=[dict(source_ts=5,text='新店',confidence=.8)]))['text'],'新店')
