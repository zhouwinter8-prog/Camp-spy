"""Observable demo contracts across evidence, grounding, memory and display."""
import io,json,tempfile,unittest
from pathlib import Path
from PIL import Image
from assistant.decision.rules import TwoStage
from assistant.perception.geometry import hud_box
from assistant.perception.ground_trigger import trigger
from assistant.understanding.grounding import ground
from assistant.memory.store import UnifiedMemory
from test_two_stage import track


class VisualContract(unittest.TestCase):
    def test_native_landscape_and_portrait_projection(self):
        self.assertEqual(hud_box([0,0,1920,1080],(1920,1080)),[0,60,640,360])
        box=hud_box([0,0,1080,1920],(1080,1920))
        self.assertEqual(box,[218.75,60,202.5,360])

    def test_old_confirmation_notifies_as_history_without_claiming_current_position(self):
        alerts=[];events=[];layer=TwoStage(lambda k,v:events.append((k,v)),alerts.append)
        t=track();t['views']+=track(frame=2)['views'];t['t_last']=2
        result=layer.observe(t,dict(category='新类别',canonical_name='新牌子'),[dict(id=1,rule=dict(categories=['新类别']))],source_ts=9)
        self.assertTrue(result['confirmable'])
        self.assertEqual([a['stage'] for a in alerts],['confirm'])
        self.assertTrue(alerts[0]['text'].startswith('刚才看到'))
        self.assertEqual(alerts[0]['track_ids'],[])
        self.assertTrue(alerts[0]['historical'])
        self.assertTrue(any(v.get('decision')=='historical_confirmed' for _,v in events))
        layer.observe(t,dict(category='新类别',canonical_name='新牌子'),[dict(id=1,rule=dict(categories=['新类别']))],source_ts=10)
        self.assertEqual(len(alerts),1)

    def test_multiple_unlisted_objects_use_one_localization(self):
        class Engine:
            def generate(self,prompt,image,**kwargs):
                if 'objects' in prompt:
                    raw=dict(objects=[dict(id=0,bbox_2d=[100,100,300,300]),dict(id=1,bbox_2d=[500,500,800,800])])
                else:raw=dict(present=True,arrow_visible=False)
                return dict(raw=json.dumps(raw),gpu_seconds=.1)
        targets=[dict(query='folded umbrella',target='折叠伞',category='物品',object_type='object'),dict(query='wallet',target='钱包',category='物品',object_type='object')]
        tasks=[dict(id=i,kind=t['target'],queries=[t['query']],rule=dict(target_kind='object',target=t['target'])) for i,t in enumerate(targets)]
        self.assertEqual(len(trigger(dict(frame_id=1,source_ts=0),{},tasks)['queries']),2)
        b=io.BytesIO();Image.new('RGB',(1920,1080)).save(b,'JPEG')
        r=ground(Engine(),b.getvalue(),[t['query'] for t in targets],targets=targets)
        self.assertEqual(r['localization_calls'],1)
        self.assertEqual({o['visual_reading'] for o in r['objects']},{'钱包','折叠伞'})
        self.assertAlmostEqual(r['objects'][0]['box'][0],192)

    def test_raw_unnamed_track_is_retrievable_without_verified_claim(self):
        with tempfile.TemporaryDirectory() as d:
            m=UnifiedMemory(Path(d)/'memory.db');t=track('');t.update(t_first=1,status='active',first_readable=None)
            t['best_view'].update(sharpness=1,quality=1,frame_path='evidence.jpg')
            m.save_track(t)
            observations=m.observations_as_of(__import__('time').time())
            self.assertEqual(observations[0]['status'],'raw')
            self.assertEqual(observations[0]['screenshot'],'evidence.jpg')
            self.assertFalse(m.entities_as_of(__import__('time').time()));m.close()

    def test_open_task_can_match_literal_evidence_without_brand_rules(self):
        from assistant.intents.matching import entity_matches
        rule=dict(categories=['任意新店'],target='任意新店',target_kind='category')
        self.assertTrue(entity_matches(dict(category='餐厅',canonical_name='任意新店'),rule))
        self.assertFalse(entity_matches(dict(category='餐厅',canonical_name='另一店铺'),rule))

    def test_second_frame_recheck_cannot_be_replaced_by_scene_scout(self):
        from types import SimpleNamespace
        from assistant.perception.ground_trigger import queue_board
        state=SimpleNamespace(ground_pending=[dict(frame_id=2,followup=True)])
        self.assertFalse(queue_board(state,dict(frame_id=3),0))
        self.assertEqual(state.ground_pending[0]['frame_id'],2)
