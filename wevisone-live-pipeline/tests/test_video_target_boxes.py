"""Fast decisions, delayed identity and real-video overlay delivery regressions."""
import tempfile
import unittest
from unittest.mock import patch

from assistant.decision.rules import TwoStage
from assistant.display.bridge import emit_alert, refresh_alert
from assistant.display.hud import overlay_state
from assistant.pipeline import Pipeline
from test_two_stage import track


class VideoTargets(unittest.TestCase):
    def layer(self):
        alerts=[]
        return TwoStage(lambda *_:None,alerts.append),alerts

    def test_exact_strong_ocr_confirms_without_waiting_for_vlm_or_second_frame(self):
        layer,alerts=self.layer()
        t=track('青禾饭庄')
        result=layer.observe(t,dict(category='未知',canonical_name='青禾饭庄',evidence={'path':'original_ppocr'}),
                             [dict(id=1,rule={'canonical_contains':'青禾饭庄'})],source_ts=1.6)
        self.assertTrue(result['confirmable'])
        self.assertEqual(result['evidence']['independent_frames'],1)
        self.assertEqual([a['stage'] for a in alerts],['confirm'])
        self.assertFalse(alerts[0]['historical'])

    def test_model_compiled_literal_target_can_also_take_the_fast_ocr_path(self):
        layer,alerts=self.layer()
        layer.observe(track('青禾饭庄'),dict(category='未知',canonical_name='青禾饭庄',evidence={'path':'original_ppocr'}),
                      [dict(id=1,rule={'target_kind':'category','target':'青禾饭庄','categories':['青禾饭庄']})])
        self.assertEqual([a['stage'] for a in alerts],['confirm'])

    def test_high_model_score_alone_still_gives_candidate(self):
        layer,alerts=self.layer()
        t=track('钱包');t['kind']='object'
        result=layer.observe(t,dict(category='物品',canonical_name='钱包',confidence=1.,
                                   evidence={'path':'ground_crop_verification','present':True,'model_frame_id':1}),
                             [dict(id=1,rule={'categories':['物品']})])
        self.assertFalse(result['confirmable'])
        self.assertEqual([a['stage'] for a in alerts],['hint'])

    def test_delayed_candidate_text_can_get_a_box_only_on_a_new_matched_view(self):
        layer,alerts=self.layer()
        t=track('青禾茶坊')
        intent=dict(id=1,kind='奶茶店',rule={'categories':['奶茶店']})
        layer.observe(t,dict(category='奶茶店',canonical_name='青禾茶坊'),[intent],source_ts=5)
        self.assertEqual([a['stage'] for a in alerts],['hint'])
        self.assertTrue(alerts[0]['historical'])
        self.assertFalse(alerts[0]['track_ids'])
        records=list(layer.records_view())
        args=({'t1':t},{},records,[intent])
        self.assertFalse(overlay_state(*args,5)['highlights'])
        t['views'].append(dict(source_ts=5,box=[100,100,200,150]))
        self.assertEqual(overlay_state(*args,5)['highlights'][0]['box'],[100,100,200,150])
        self.assertFalse(overlay_state(*args,6)['highlights'])

    def test_buffered_image_uses_its_own_box_and_preserves_confirmed_name(self):
        t=track('青禾茶坊',frame=5)
        record=dict(intent_id=1,track_id='t1',entity_id='e',outcome='confirmed',created=1,
                    source_ts=1,created_source=5.5,coarse_text='青禾茶坊',historical=True)
        intent=dict(id=1,kind='奶茶店',rule={})
        args=({'t1':t},{'e':{'canonical_name':'noise'}},[record],[intent])
        hud=overlay_state(*args,5,decision_source_ts=5.5)
        self.assertEqual(hud['highlights'][0]['label'],'青禾茶坊')
        self.assertEqual(hud['tasks'][0]['name'],'青禾茶坊')
        self.assertFalse(overlay_state(*args,5,decision_source_ts=9)['highlights'])
        t['views'][-1]['text']='另一家完全不同的店'
        self.assertFalse(overlay_state(*args,5,decision_source_ts=5.5)['highlights'])

    def test_text_box_uses_matching_ocr_part_instead_of_neighboring_advert(self):
        t=track('青禾饭庄 广告',frame=1)
        t['views'][0]['parts']=[dict(text='青禾饭庄',confidence=.99,box=[20,30,80,50]),dict(text='广告',confidence=.99,box=[100,10,400,250])]
        record=dict(intent_id=1,track_id='t1',entity_id='e',outcome='confirmed',created=1,source_ts=1,coarse_text='青禾饭庄')
        hud=overlay_state({'t1':t},{},[record],[dict(id=1,kind='餐厅',rule={})],1)
        self.assertEqual(hud['highlights'][0]['box'],[20,30,80,50])

    def test_text_classification_is_not_starved_by_repeated_scene_search(self):
        import time
        with tempfile.TemporaryDirectory() as folder:
            p=Pipeline(folder);p.agent.add('奶茶');now=time.time()
            t=track('青禾茶坊');t.update(t_first=1,status='active',first_readable=1)
            p.entity_table['t1']=t;p.state['source_ts']=1
            p.fast_pending['t1']=dict(track_id='t1',text='青禾茶坊',view=t['views'][0],enqueued_at=now-3,source_ts=1)
            p.ground_pending=[dict(frame_id=1,source_ts=1,queries=['object'],queued_at=now)]
            batch,fast,ground,_,_=p.select_work(now)
            self.assertEqual([i['text'] for i in fast],['青禾茶坊'])
            self.assertIsNone(ground)
            p.memory.close()

    def test_object_search_is_not_starved_by_text_backlog(self):
        import time
        with tempfile.TemporaryDirectory() as folder:
            p=Pipeline(folder);now=time.time();p.state['source_ts']=1
            t=track('青禾茶坊');t.update(t_first=1,status='active',first_readable=1)
            p.entity_table['t1']=t
            p.fast_pending['t1']=dict(track_id='t1',text='青禾茶坊',view=t['views'][0],enqueued_at=now-3,source_ts=1)
            p.ground_pending=[dict(frame_id=1,source_ts=1,queries=['object'],queued_at=now-3)]
            batch,fast,ground,_,_=p.select_work(now)
            self.assertIsNotNone(ground)
            p.memory.close()

    def test_alerts_rotate_without_inventing_display_receipts(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Pipeline(folder)
            for number in (1,2,3):
                with patch('assistant.display.bridge.time.time',return_value=100):
                    emit_alert(p,dict(alert_id=str(number),stage='confirm',intent=number,
                                      canonical_name=str(number),category='未知',text=str(number),created=100))
            self.assertEqual(p.state['alert']['alert_id'],'1')
            refresh_alert(p,102.1)
            self.assertEqual(p.state['alert']['alert_id'],'2')
            refresh_alert(p,104.2)
            self.assertEqual(p.state['alert']['alert_id'],'3')
            self.assertTrue(all('hud_source_ts' not in a for a in p.alerts))
            p.memory.close()

    def test_confirmation_replaces_its_candidate_and_mode_changes_retire_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Pipeline(folder)
            for stage in ('hint','confirm'):
                emit_alert(p,dict(alert_id=stage,stage=stage,intent=1,hint_key='same',
                                  canonical_name='钱包',category='物品',text=stage,created=100))
            self.assertEqual(p.state['alert']['stage'],'confirm')
            p.mode_generation+=1;p.state['alert']=None
            refresh_alert(p)
            self.assertIsNone(p.state['alert'])
            p.memory.close()

    def test_object_search_starts_before_ocr_finishes(self):
        import io
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            p=Pipeline(folder)
            p.memory.add_intent(dict(kind='任意物品',rule=dict(target_kind='object',target='任意物品'),queries=['an object']),'找任意物品')
            buf=io.BytesIO();Image.new('RGB',(96,54)).save(buf,'JPEG')
            p.submit(buf.getvalue(),0)
            self.assertEqual(p.state['scanned'],0)
            self.assertEqual(p.ground_pending[0]['frame_id'],1)
            p.memory.close()

    def test_taxonomy_icon_sets_type_and_symbol_query(self):
        from assistant.perception.ground_trigger import query_tasks
        task=dict(id=1,kind='厕所标识',queries=['公共卫生间设施'],rule=dict(target_kind='object',categories=['厕所标识'],target='厕所'))
        result=query_tasks([task])
        self.assertEqual(result[0]['object_type'],'icon')
        self.assertEqual(result[0]['query'],'restroom sign')

    def test_named_ocr_preserves_classified_name_before_confirmation(self):
        from types import SimpleNamespace
        from assistant.decision.evidence import apply_named_ocr
        t=track('青禾NADDE',frame=1)
        t['views']+=track('青禾',frame=2)['views']+track('UE',frame=3)['views']
        t['t_last']=3
        state=SimpleNamespace(track_categories={'e':dict(canonical_name='青禾NADDE',category='奶茶店')})
        with patch('assistant.decision.evidence.publish') as publish:
            apply_named_ocr(state,t,t['views'][-1])
        self.assertEqual(publish.call_args.args[2]['canonical_name'],'青禾')

    def test_position_updates_do_not_add_semantic_votes(self):
        import io,time
        from PIL import Image
        from assistant.decision.evidence import publish
        from assistant.perception.live_projection import schedule
        class Backend:
            def track(self,*_):raise AssertionError('sequence path required')
            def track_sequence(self,frames,seeds):
                return [dict(frame_id=f['frame_id'],objects=[dict(kind='object',query='object',box=[20,20,60,60],confidence=.95,cpu_tracked=True,reference_track_id='t1')]) for f in frames]
        with tempfile.TemporaryDirectory() as folder:
            p=Pipeline(folder,backend=Backend())
            p.memory.add_intent(dict(kind='任意物品',rule=dict(categories=['物品'],target_kind='object',target='任意物品'),queries=['object']),'找任意物品')
            image=__import__('pathlib').Path(folder)/'image.jpg';Image.effect_noise((96,96),80).convert('RGB').save(image)
            t=track('',frame=0);t.update(kind='object',query='object',ground_verified=True,t_first=0,status='active')
            t['views'][0].update(frame_path=str(image),original_path=str(image),original_size=[96,96],coordinate_space='original',sharpness=1,quality=1)
            t['best_view']=t['views'][0];p.entity_table['t1']=t;p.state['source_ts']=0
            publish(p,t,dict(category='物品',canonical_name='任意物品',evidence=dict(model_frame_id=0,present=True)),t['views'][0])
            frame=dict(frame_id=1,source_ts=.5,frame_path=str(image),original_path=str(image),original_size=[96,96])
            p.latest=frame;p.projection_frames=[frame];p.state['source_ts']=.5
            schedule(p)
            deadline=time.monotonic()+2
            while getattr(p,'projection_busy',False) and time.monotonic()<deadline:time.sleep(.01)
            self.assertFalse(getattr(p,'projection_busy',False))
            self.assertEqual(p.entity_table['t1']['t_last'],.5)
            self.assertEqual(len(p.hints.votes['e']),1)
            self.assertEqual([a['stage'] for a in p.alerts],['hint'])
            self.assertTrue(p.hud(.5)['highlights'])
            p.memory.close()


if __name__=='__main__':unittest.main()
