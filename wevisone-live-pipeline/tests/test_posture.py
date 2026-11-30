import copy
import math
import unittest
from assistant.perception.posture import PostureMonitor,normalize_people,torso_features
from assistant.perception.pose_backend import from_mmpose


def person(angle=0,identity='hiker',offset=0,score=.95):
    radians=math.radians(angle);hip=(250+offset,300);shoulder=(hip[0]+100*math.sin(radians),hip[1]-100*math.cos(radians))
    points=[[250+offset,100] for _ in range(17)]
    for a,b,center in [(5,6,shoulder),(11,12,hip)]:
        points[a]=[center[0]-30,center[1]];points[b]=[center[0]+30,center[1]]
    for i in [13,14]:points[i]=[hip[0]+(-20 if i==13 else 20),380]
    for i in [15,16]:points[i]=[hip[0]+(-20 if i==15 else 20),450]
    return dict(track_id=identity,keypoints=points,keypoint_scores=[score]*17,bbox=[150+offset,50,400+offset,470])


class PostureTests(unittest.TestCase):
    def setUp(self):self.m=PostureMonitor();self.size=[1000,600]
    def update(self,angle,t,**kwargs):return self.m.update([person(angle)],self.size,t,**kwargs)
    def test_sustained_lean_requires_distinct_frames_and_time(self):
        self.assertIsNone(self.update(30,0)['event'])
        self.assertEqual(self.update(30,0)['status'],'ignored')
        self.assertIsNone(self.update(30,.4)['event'])
        event=self.update(30,.8)['event'];self.assertEqual(event['type'],'suspected_side_lean')
        self.assertFalse(event['stop_executed']);self.assertTrue(event['stop_requested'])
    def test_brief_lean_does_not_trigger(self):
        self.update(30,0);self.update(30,.2)
        for t in [.4,.6,.8,1.]:self.assertIsNone(self.update(0,t)['event'])
    def test_low_confidence_and_gap_reset_evidence(self):
        self.update(30,0);self.update(30,.3)
        self.assertEqual(self.m.update([person(30,score=.1)],self.size,.5)['status'],'unobservable')
        self.assertIsNone(self.update(30,.8)['event']);self.assertIsNone(self.update(30,1.1)['event'])
        self.assertIsNone(self.update(30,1.7)['event'])
    def test_single_frame_even_large_angle_cannot_trigger(self):
        self.assertEqual(self.update(70,0)['status'],'lean-candidate')
    def test_out_of_order_frame_has_no_side_effect(self):
        self.update(30,1);before=self.m.__dict__.copy();self.update(30,.5)
        self.assertEqual(self.m.__dict__,before)
    def test_repeated_lean_deduplicates_until_sustained_recovery(self):
        for t in [0,.4,.8]:out=self.update(30,t)
        identity=out['event']['incident_id']
        for t in [1.2,1.6,2.]:self.assertIsNone(self.update(30,t)['event'])
        for t in [2.4,2.8,3.2,3.3]:out=self.update(0,t)
        # Recovery occurs after 0.8 seconds; the next frame remains upright.
        self.assertIsNone(self.m.incident)
        for t in [3.6,4.,4.4]:out=self.update(-30,t)
        self.assertNotEqual(out['event']['incident_id'],identity)
    def test_multiple_people_require_selection(self):
        rows=[person(identity='a'),person(identity='b',offset=500)]
        self.assertEqual(self.m.update(rows,self.size,0)['reason'],'target-ambiguous')
        self.m.select([.25,.5]);self.m.update(rows,self.size,.1)
        self.assertEqual(self.m.identity,'a')
    def test_lost_target_never_switches_to_another_identity(self):
        self.update(0,0)
        self.assertEqual(self.m.update([person(identity='stranger')],self.size,1.2)['status'],'unobservable')
        self.assertEqual(self.m.update([person()],self.size,1.5)['reason'],'target-lost-reselect-required')
    def test_profile_or_occlusion_cannot_trigger_side_lean(self):
        row=person(40);row['keypoints'][6]=[row['keypoints'][5][0]+5,row['keypoints'][5][1]]
        self.assertFalse(torso_features(row)['observable'])
    def test_camera_roll_is_subtracted_when_available(self):
        row=person(30);self.assertEqual(torso_features(row,camera_roll_deg=30)['angle_deg'],0)
        self.assertEqual(torso_features(row)['camera_reference'],'assumed-level-camera')
    def test_invalid_schema_rejected_instead_of_creating_evidence(self):
        for row in [{},None,dict(person(),keypoint_scores=[.9]*16),dict(person(),keypoints=[[float('nan'),2]]*17)]:
            with self.assertRaises(ValueError):normalize_people([row],self.size)
    def test_mmpose_predictions_keep_coordinates_and_schema(self):
        row=person();result=from_mmpose({'predictions':[[row]]},self.size)
        self.assertEqual(result[0]['keypoints'],row['keypoints'])
        self.assertEqual(len(result[0]['keypoint_scores']),17)
    def test_no_id_target_matching_does_not_select_largest_person(self):
        row=person(identity=None);self.m.update([row],self.size,0)
        stranger=person(identity=None,offset=500)
        self.assertEqual(self.m.update([stranger],self.size,.3)['status'],'unobservable')


if __name__=='__main__':unittest.main()
