"""Independent latest-frame pose worker and bounded posture-checkin integration."""
import copy
import threading
import time
from assistant.perception.posture import PostureMonitor,normalize_people,number


class PoseService:
    def __init__(self,pipeline,backend=None,backend_name='external',config=None):
        self.p=pipeline;self.backend=backend;self.backend_name=backend_name
        self.monitor=PostureMonitor(config);self.condition=threading.Condition()
        self.pending=None;self.closed=False;self.thread=None
        self.revision=0;self.image_jpeg=None
        self.p.state['pose']=dict(enabled=True,backend=backend_name,status='ready' if backend is None else 'loading',people=[],keypoint_schema='coco17')
        if backend is not None:
            self.thread=threading.Thread(target=self._work,name='posture-pose',daemon=True);self.thread.start()

    def offer(self,frame):
        if self.backend is None:return
        with self.condition:
            self.pending=(frame,frame.get('pose_revision',self.revision));self.condition.notify()

    def reset(self):
        with self.condition:self.pending=None
        self.monitor.reset()
        self.revision+=1;self.image_jpeg=None
        self.p.state['pose'].update(status='paused' if self.p.state['mode']!='vision' else 'ready',people=[],posture=None)

    def select(self,point):
        with self.p.lock:
            self.monitor.select(point)
            self.revision+=1;self.image_jpeg=None
            self.p.state['pose'].update(posture=None,people=[],status='selecting')

    def _work(self):
        try:
            model=self.backend() if callable(self.backend) else self.backend
            with self.p.lock:self.p.state['pose'].update(status='ready')
        except Exception as error:
            with self.p.lock:self.p.state['pose'].update(status='error',error=str(error)[:200])
            return
        while True:
            with self.condition:
                while self.pending is None and not self.closed:self.condition.wait()
                if self.closed:return
                frame,revision=self.pending;self.pending=None
            started=time.monotonic()
            try:
                people,size=model.infer(frame['jpeg'])
                self.accept(people,size,frame['source_ts'],generation=frame.get('mode_generation',0),
                            received=frame['received'],frame_id=frame['frame_id'],
                            inference_ms=round((time.monotonic()-started)*1000,2),revision=revision,image_jpeg=frame['jpeg'])
            except Exception as error:
                with self.p.lock:
                    if self.p.mode_generation==frame.get('mode_generation',0) and self.p.state['mode']=='vision':
                        self.p.state['pose'].update(status='error',error=type(error).__name__)

    def external(self,body):
        if self.backend is not None:raise ValueError('external pose input requires external backend')
        size=body['image_size'];people=normalize_people(body['people'],size)
        return self.accept(people,size,body['source_ts'],camera_roll_deg=body.get('camera_roll_deg'))

    def accept(self,people,size,source_ts,generation=None,received=None,frame_id=None,camera_roll_deg=None,inference_ms=None,revision=None,image_jpeg=None):
        if not number(source_ts) or not 0<=source_ts<864000:raise ValueError('invalid source_ts')
        with self.p.lock:
            if self.closed or self.p.state['mode']!='vision':raise ValueError('pose requires active vision mode')
            if generation is not None and generation!=self.p.mode_generation:return dict(status='ignored',reason='mode-changed')
            if revision is not None and revision!=self.revision:return dict(status='ignored',reason='pose-target-changed')
            if received is not None and (time.time()-received>self.monitor.config['max_result_age_s'] or
                    self.p.state.get('source_ts',source_ts)-source_ts>self.monitor.config['max_result_age_s']):
                return dict(status='ignored',reason='stale-result')
            outcome=self.monitor.update(people,size,source_ts,camera_roll_deg)
            if outcome['status']=='ignored':return outcome
            self.image_jpeg=image_jpeg
            self.p.state['pose']=dict(enabled=True,backend=self.backend_name,status='ready',keypoint_schema='coco17',
                                      image_size=size,people=people,posture=outcome,frame_id=frame_id,source_ts=source_ts,
                                      updated_at=time.time(),inference_ms=inference_ms,source='external-keypoints' if self.backend is None else 'local-model')
            if outcome.get('event'):self._event(outcome['event'])
            return copy.deepcopy(outcome)

    def preview(self):
        import io,base64
        from PIL import Image,ImageDraw
        with self.p.lock:
            self.expire()
            pose=copy.deepcopy(self.p.state['pose']);jpeg=self.image_jpeg
        if not jpeg or pose.get('status')!='ready':return dict(png='',pose=pose)
        image=Image.open(io.BytesIO(jpeg)).convert('RGB');image.thumbnail((640,360));draw=ImageDraw.Draw(image)
        sx=image.width/pose['image_size'][0];sy=image.height/pose['image_size'][1]
        edges=[(5,6),(5,7),(7,9),(6,8),(8,10),(5,11),(6,12),(11,12),(11,13),(13,15),(12,14),(14,16)]
        for person in pose['people']:
            points=person['keypoints'];scores=person['keypoint_scores']
            for a,b in edges:
                if min(scores[a],scores[b])>=self.monitor.config['min_score']:
                    draw.line([(points[i][0]*sx,points[i][1]*sy) for i in (a,b)],fill='#7cea84',width=2)
            for point,score in zip(points,scores):
                if score>=self.monitor.config['min_score']:
                    x,y=point[0]*sx,point[1]*sy;draw.ellipse((x-2,y-2,x+2,y+2),fill='#ffca52')
        out=io.BytesIO();image.save(out,'PNG')
        return dict(png=base64.b64encode(out.getvalue()).decode(),pose=pose)

    def expire(self):
        pose=self.p.state['pose']
        for request in self.p.state.get('motion_requests',[]):
            if request['status']=='awaiting-device-adapter' and time.time()>request['expires_at']:
                request['status']='expired-unhandled'
        if pose.get('updated_at') and time.time()-pose['updated_at']>self.monitor.config['max_result_age_s'] and pose['status']=='ready':
            pose.update(status='stale',people=[],posture=dict(status='unobservable',reason='stale-input'))
            self.image_jpeg=None

    def _event(self,event):
        event=dict(event,created=time.time(),source=self.backend_name)
        event.update(frame_id=self.p.state['pose'].get('frame_id'),coordinate_space='original-image-pixels')
        self.p.memory.event(event['type'],event)
        if event['type']=='suspected_side_lean':
            self.p.state['posture_checkin']=dict(event,status='awaiting-user')
            requests=self.p.state.setdefault('motion_requests',[])
            requests.append(dict(request_id=event['incident_id'],action='stop',reason='suspected_side_lean',
                                 status='awaiting-device-adapter',executed=False,source_ts=event['source_ts'],
                                 expires_at=event['created']+self.monitor.config['max_result_age_s']))
            del requests[:-20]
            self.p.emit_alert(dict(alert_id='posture:'+event['incident_id'],stage='posture',
                                   text='先站稳，需要休息吗？',source_ts=event['source_ts'],created=event['created'],
                                   canonical_name='疑似画面侧倾',category='posture',track_ids=[]))
        elif self.p.state.get('posture_checkin',{}).get('incident_id')==event['incident_id']:
            self.p.state['posture_checkin'].update(posture_recovered=True,recovered_source_ts=event['source_ts'])

    def acknowledge(self,incident_id,response):
        if response not in {'okay','help'}:raise ValueError('response must be okay or help')
        with self.p.lock:
            checkin=self.p.state.get('posture_checkin')
            if not checkin or incident_id!=checkin['incident_id']:raise ValueError('posture checkin expired')
            if checkin['status']!='awaiting-user':raise ValueError('posture checkin already answered')
            checkin.update(status='user-responded',response=response,responded_at=time.time())
            self.p.memory.event('posture_user_response',dict(incident_id=incident_id,response=response))
            return copy.deepcopy(checkin)

    def close(self):
        with self.condition:self.closed=True;self.pending=None;self.condition.notify_all()


def configure_pose(pipeline,backend='external',model_dir=None,config=None):
    from assistant.config import CONFIG
    factory=None
    if backend=='rtmpose':
        from assistant.perception.pose_backend import RTMPoseBackend
        factory=lambda:RTMPoseBackend(model_dir)
    elif backend!='external':raise ValueError('pose backend must be rtmpose or external')
    pipeline.pose_service=PoseService(pipeline,factory,backend_name=backend,config=CONFIG.get('posture',{}) if config is None else config)
    return pipeline.pose_service
