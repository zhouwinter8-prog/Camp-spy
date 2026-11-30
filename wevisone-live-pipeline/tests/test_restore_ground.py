import unittest
from assistant.perception.ground_trigger import trigger
from assistant.understanding.grounding import verified_category
from assistant.understanding.text_classifier import TAXONOMY

class RestoreGround(unittest.TestCase):
    def test_open_object_needs_task_but_not_board_or_taxonomy(self):
        task=dict(id=1,kind='折叠伞',queries=['folded umbrella'],rule=dict(target_kind='object',target='折叠伞'))
        frame=dict(frame_id=2,source_ts=.5)
        self.assertIsNotNone(trigger(frame,{},[task]))
        self.assertIsNone(trigger(frame,{},[]))
        self.assertIsNone(trigger(frame,{},[dict(task,rule=dict(target_kind='name'))]))
    def test_free_prose_does_not_authorize_visual_sighting(self):
        self.assertIsNone(verified_category('公共厕所','restroom sign'))
        self.assertIsNone(verified_category('没有公共厕所','restroom sign'))
    def test_two_frames_same_board_or_nearby_position(self):
        from assistant.decision.ground_votes import GroundVotes
        votes=GroundVotes()
        self.assertFalse(votes.accept('category',1,1,[100,100,120,120],['board'])['confirmed'])
        self.assertFalse(votes.accept('category',1,1,[100,100,120,120],['board'])['confirmed'])
        self.assertTrue(votes.accept('category',2,2,[150,50,170,70],['board'])['confirmed'])
        self.assertFalse(votes.accept('other',3,3,[150,50,170,70],['board'])['confirmed'])
        self.assertFalse(votes.accept('category',4,20,[800,400,820,420],['new'])['confirmed'])
        votes=GroundVotes();votes.accept('category',1,1,[100,100,120,120])
        self.assertTrue(votes.accept('category',2,2,[105,105,125,125])['confirmed'])
    def test_expired_ground_retained_without_dispatch(self):
        import tempfile,time
        from assistant.pipeline import Pipeline
        with tempfile.TemporaryDirectory() as tmp:
            p=Pipeline(tmp);now=time.time();p.feed_epoch=now-100;p.state['source_ts']=100;p.calls=[dict(gpu_seconds=100)]
            # Real intent creation through the existing command service.
            p.command('找厕所')
            p.ground_pending=[dict(frame_id=1,source_ts=0,queued_at=now-10,board_trigger=True,queries=[t['query'] for t in __import__('assistant.perception.ground_trigger',fromlist=['query_tasks']).query_tasks(p.memory.pending())],board_track_ids=[])]
            batch,fast,ground,_,_=p.select_work(now)
            self.assertIsNone(ground)
            self.assertIn(('ground',1),p.memory_pending)
            p.memory.close()
    def test_verified_crop_hints_then_confirms_without_classifier(self):
        import tempfile,time
        from pathlib import Path
        from PIL import Image
        from assistant.pipeline import Pipeline
        from assistant.perception.fallback import apply_ground
        class Backend:
            def ground(self,*_):
                return dict(gpu_seconds=.1,calls=[],objects=[dict(kind='object',box=[100,100,140,140],category='厕所标识',query='restroom sign',visual_reading='公共厕所',raw='公共厕所',confidence=.85)])
        with tempfile.TemporaryDirectory() as tmp:
            frame=Path(tmp)/'frame.jpg';original=Path(tmp)/'original.jpg'
            Image.new('RGB',(960,540)).save(frame);Image.new('RGB',(1920,1080)).save(original)
            p=Pipeline(tmp,backend=Backend());p.feed_epoch=time.time();p.command('找厕所')
            for fid in [1,2]:
                g=dict(frame_id=fid,source_ts=(fid-1)*.5,frame_path=str(frame),original_path=str(original),original_size=[1920,1080],queries=['restroom sign'],board_ids=['board'],board_track_ids=[])
                # A real current board supplies a future screen-exit deadline.
                v=dict(frame_id=fid,source_ts=g['source_ts'],box=[100,100,300,120])
                p.entity_table['board']=dict(track_id='board',kind='text',views=[v],t_last=g['source_ts'],status='active')
                g['board_track_ids']=['board']
                p.state['source_ts']=g['source_ts']
                apply_ground(p,g)
                stages=[a['stage'] for a in p.alerts]
                self.assertIn('hint',stages)
                self.assertEqual('confirm' in stages,fid==2)
            self.assertEqual(sum(a['stage']=='confirm' for a in p.alerts),1)
            self.assertFalse(p.ground_inflight)
            count=len(p.alerts);p.feed_epoch=time.time()-100
            p.state['source_ts']=100
            apply_ground(p,dict(g,frame_id=3,channel='memory'))
            self.assertEqual(len(p.alerts),count)
            self.assertTrue(p.memory.rows("SELECT * FROM events WHERE type='ground_history_retained'"))
            p.memory.close()
    def test_latest_pending_frame_does_not_start_parallel_ground(self):
        import tempfile,time
        from assistant.pipeline import Pipeline
        from assistant.perception.ground_trigger import queue_board
        with tempfile.TemporaryDirectory() as tmp:
            p=Pipeline(tmp);p.feed_epoch=time.time();p.command('找厕所')
            for fid in [1,2]:
                v=dict(frame_id=fid,source_ts=(fid-1)*.5,text='↑ 任意地点',box=[100,100,300,120])
                p.entity_table['board']=dict(track_id='board',kind='text',views=[v],t_last=v['source_ts'])
                self.assertTrue(queue_board(p,dict(frame_id=fid,source_ts=v['source_ts'],visual_change=True),time.time()))
                self.assertFalse(queue_board(p,dict(frame_id=fid,source_ts=v['source_ts'],visual_change=True),time.time()))
            self.assertEqual([g['frame_id'] for g in p.ground_pending],[2])
            self.assertIn(('ground',1),p.memory_pending)
            p.ground_inflight=True
            self.assertIsNone(p.select_work(time.time())[2])
            p.ground_inflight=False
            self.assertEqual(p.select_work(time.time())[2]['frame_id'],2)
            p.memory.close()
