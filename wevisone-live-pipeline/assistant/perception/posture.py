"""COCO-17 image-plane posture evidence, target association and temporal decisions.

This detects sustained projected torso lean, not a fall or a medical condition.
"""
import math
import uuid

DEFAULTS = dict(min_score=.55, lean_deg=25., recover_deg=12., hold_s=.7,
                recover_s=.8, min_frames=3, max_gap_s=.5, target_gap_s=1.,
                min_shoulder_ratio=.35, min_torso_px=20., max_result_age_s=1.5)
COCO17 = ['nose','left_eye','right_eye','left_ear','right_ear','left_shoulder',
          'right_shoulder','left_elbow','right_elbow','left_wrist','right_wrist',
          'left_hip','right_hip','left_knee','right_knee','left_ankle','right_ankle']


def number(value):
    return type(value) in (int,float) and math.isfinite(value)


def normalize_people(people, image_size):
    if not isinstance(image_size,(list,tuple)) or len(image_size)!=2 or not all(number(x) and x>0 for x in image_size):
        raise ValueError('image_size must contain width,height')
    if not isinstance(people,list) or len(people)>30: raise ValueError('people must be a list of at most 30')
    result=[];width,height=image_size
    for row in people:
        if not isinstance(row,dict):raise ValueError('invalid person')
        points=row.get('keypoints');scores=row.get('keypoint_scores')
        if not isinstance(points,list) or len(points)!=17 or not isinstance(scores,list) or len(scores)!=17:
            raise ValueError('COCO-17 keypoints and keypoint_scores required')
        if any(not isinstance(p,(list,tuple)) or len(p)!=2 or not all(number(v) for v in p) for p in points):
            raise ValueError('invalid keypoint coordinates')
        if any(not number(v) or not 0<=v<=1 for v in scores):raise ValueError('invalid keypoint score')
        if any(abs(p[0])>width*4 or abs(p[1])>height*4 for p in points):raise ValueError('keypoint outside permitted extent')
        visible=[p for p,s in zip(points,scores) if s>=.3]
        if not visible:continue
        box=row.get('bbox')
        if box is None:box=[min(p[0] for p in visible),min(p[1] for p in visible),max(p[0] for p in visible),max(p[1] for p in visible)]
        if not isinstance(box,(list,tuple)) or len(box)!=4 or not all(number(v) for v in box) or box[2]<=box[0] or box[3]<=box[1]:
            raise ValueError('invalid xyxy bbox')
        identity=row.get('track_id')
        if identity is not None and (not isinstance(identity,(str,int)) or len(str(identity))>100):raise ValueError('invalid track_id')
        result.append(dict(keypoints=points,keypoint_scores=scores,bbox=list(box),track_id=str(identity) if identity is not None else None))
    return result


def torso_features(person, config=None, camera_roll_deg=None):
    cfg=dict(DEFAULTS,**(config or {}));points=person['keypoints'];scores=person['keypoint_scores']
    indices=(5,6,11,12)
    if any(scores[i]<cfg['min_score'] for i in indices):return dict(observable=False,reason='low-confidence-torso')
    shoulder=[sum(points[i][j] for i in (5,6))/2 for j in (0,1)]
    hip=[sum(points[i][j] for i in (11,12))/2 for j in (0,1)]
    dx=shoulder[0]-hip[0];dy=hip[1]-shoulder[1];length=math.hypot(dx,dy)
    width=math.dist(points[5],points[6])
    if length<cfg['min_torso_px']:return dict(observable=False,reason='torso-too-small')
    if dy<=0:return dict(observable=False,reason='torso-orientation-uncertain')
    if width/length<cfg['min_shoulder_ratio']:return dict(observable=False,reason='profile-or-occluded')
    angle=math.degrees(math.atan2(dx,dy))
    # Positive roll is the image's projected-vertical clockwise rotation.
    corrected=angle-(camera_roll_deg if camera_roll_deg is not None else 0.)
    return dict(observable=True,angle_deg=round(corrected,2),raw_angle_deg=round(angle,2),
                side='image-right' if corrected>=0 else 'image-left',
                shoulder_mid=shoulder,hip_mid=hip,shoulder_ratio=round(width/length,3),
                camera_reference='roll-corrected' if camera_roll_deg is not None else 'assumed-level-camera',
                basis='2d-projected-torso-not-fall-diagnosis')


def overlap(a,b):
    area=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    union=(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-area
    return area/union if union else 0.


class PostureMonitor:
    def __init__(self,config=None):
        self.config=dict(DEFAULTS,**(config or {}));self.reset()

    def reset(self):
        self.last_ts=None;self.box=None;self.identity=None;self.last_seen=None
        self.locked=False;self.lost=False;self.requested_point=None
        self.since=None;self.count=0;self.recover_since=None;self.recover_count=0;self.incident=None

    def select(self,point):
        if not isinstance(point,list) or len(point)!=2 or not all(number(v) and 0<=v<=1 for v in point):
            raise ValueError('target point must be normalized [x,y]')
        self.reset();self.requested_point=point

    def _target(self,people,size,ts):
        candidates=people
        if self.requested_point:
            x=self.requested_point[0]*size[0];y=self.requested_point[1]*size[1]
            candidates=[p for p in people if p['bbox'][0]<=x<=p['bbox'][2] and p['bbox'][1]<=y<=p['bbox'][3]]
        elif self.locked:
            if self.lost:return None,'target-lost-reselect-required'
            if self.identity is not None:
                candidates=[p for p in people if p['track_id']==self.identity]
            else:
                candidates=[p for p in people if overlap(self.box,p['bbox'])>=.35]
                candidates=sorted(candidates,key=lambda p:overlap(self.box,p['bbox']),reverse=True)
                if len(candidates)>1 and overlap(self.box,candidates[0]['bbox'])-overlap(self.box,candidates[1]['bbox'])<.15:
                    candidates=[]
                else:candidates=candidates[:1]
        if len(candidates)!=1:
            if self.locked and self.last_seen is not None and ts-self.last_seen>self.config['target_gap_s']:self.lost=True
            return None,'target-ambiguous' if len(candidates)>1 else 'target-not-visible'
        person=candidates[0]
        if self.locked and self.last_seen is not None and ts-self.last_seen>self.config['target_gap_s']:
            self.lost=True;return None,'target-lost-reselect-required'
        self.box=person['bbox'];self.identity=person['track_id'];self.last_seen=ts;self.locked=True;self.requested_point=None
        return person,None

    def update(self,people,size,ts,camera_roll_deg=None):
        if not number(ts) or ts<0:raise ValueError('invalid source_ts')
        if camera_roll_deg is not None and (not number(camera_roll_deg) or abs(camera_roll_deg)>90):raise ValueError('invalid camera roll')
        if self.last_ts is not None and ts<=self.last_ts:return dict(status='ignored',reason='out-of-order',event=None)
        gap=self.last_ts is not None and ts-self.last_ts>self.config['max_gap_s']+1e-6;self.last_ts=ts
        person,reason=self._target(people,size,ts)
        feature=torso_features(person,self.config,camera_roll_deg) if person else dict(observable=False,reason=reason)
        base=dict(source_ts=ts,target_id=self.identity,target_bbox=self.box,features=feature,event=None,incident_id=self.incident)
        if gap or not feature['observable']:
            self.since=None;self.count=0;self.recover_since=None;self.recover_count=0
        if not feature['observable']:return dict(base,status='unobservable',reason=feature['reason'])
        angle=abs(feature['angle_deg'])
        if self.incident:
            if angle<=self.config['recover_deg']:
                if self.recover_since is None:self.recover_since=ts
                self.recover_count+=1
                if ts-self.recover_since>=self.config['recover_s'] and self.recover_count>=self.config['min_frames']:
                    event=dict(type='posture_recovered',incident_id=self.incident,source_ts=ts)
                    self.incident=None;self.since=None;self.count=0
                    return dict(base,status='upright',event=event,incident_id=None)
            else:self.recover_since=None;self.recover_count=0
            return dict(base,status='checkin-pending')
        if angle>=self.config['lean_deg']:
            if self.since is None:self.since=ts;self.count=0
            self.count+=1
            if ts-self.since>=self.config['hold_s'] and self.count>=self.config['min_frames']:
                self.incident=uuid.uuid4().hex
                event=dict(type='suspected_side_lean',incident_id=self.incident,source_ts=ts,
                           since=self.since,frames=self.count,features=feature,
                           question='我看到画面里你有些侧倾，需要停下休息吗？',
                           stop_requested=True,stop_executed=False,confirmation='unconfirmed')
                return dict(base,status='checkin-pending',event=event,incident_id=self.incident)
            return dict(base,status='lean-candidate',duration_s=round(ts-self.since,3),frames=self.count)
        self.since=None;self.count=0
        return dict(base,status='upright')
