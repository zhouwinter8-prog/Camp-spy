"""Temporal and geometry checks for the offline MP4 exporter (no model/SDK)."""
import json
from pathlib import Path
import tempfile
import unittest
from export_video import RunReplay, Timeline, geometry, project


class VideoExport(unittest.TestCase):
    def test_projection_uses_the_exact_video_contain_rectangle(self):
        viewport=geometry(720,1280)
        self.assertEqual(viewport,(219,60,202,360))
        self.assertEqual(project([0,0,720,1280],[720,1280],viewport),[219,60,202,360])
        self.assertEqual(project([-20,-10,800,1500],[720,1280],viewport),[219,60,202,360])
        self.assertIsNone(project([100,0,90,100],[720,1280],viewport))
        self.assertEqual(geometry(1920,1080),(0,60,640,360))

    def test_timeline_never_selects_a_future_state(self):
        timeline=Timeline([{'at':1,'state':{'agent':{'reply':'新的'}}}])
        self.assertNotIn('reply',timeline.at(0)['state']['agent'])
        self.assertEqual(timeline.at(1)['state']['agent']['reply'],'新的')
        self.assertEqual(timeline.at(2)['state']['agent']['reply'],'新的')
        with self.assertRaises(ValueError):Timeline([])

    def replay(self,folder,views):
        (folder/'ocr-cache.json').write_text(json.dumps([{'source_ts':0}]))
        (folder/'ground-cache.json').write_text(json.dumps([{'source_ts':0,'objects':[{'accepted':True}]}]))
        record={'outcome':'confirmed','confirmed_source':1,'track_id':'object','coarse_text':'钱包'}
        export={'hint_records':[record],'tracks':[{'kind':'object','track_id':'object','views':views}]}
        (folder/'evaluation-export.json').write_text(json.dumps(export))
        return RunReplay(folder,geometry(640,360),30)

    @staticmethod
    def view(t,x):
        return {'source_ts':t,'box':[x,20,x+30,60],'original_size':[640,360],'coordinate_space':'original'}

    def test_confirmation_does_not_leak_backwards_from_final_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            replay=self.replay(Path(tmp),[self.view(0,0),self.view(.5,40),self.view(1,80)])
            before=replay.at(.5)['state']
            self.assertEqual(before['tasks'][0]['status'],'待确认')
            self.assertEqual(before['highlights'][0]['state'],'maybe')
            after=replay.at(1)['state']
            self.assertEqual(after['tasks'][0]['status'],'已找到')
            self.assertEqual(after['highlights'][0]['state'],'found')

    def test_interpolation_only_between_adjacent_same_track_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            replay=self.replay(Path(tmp),[self.view(0,0),self.view(.5,40),self.view(2,100)])
            middle=replay.at(.25)['state']['highlights'][0]
            self.assertEqual(middle['box'],[20,80,30,40])
            self.assertTrue(replay.used_interpolation)
            self.assertEqual(replay.at(1)['state']['highlights'],[],'no box across a missing observation')
            self.assertEqual(replay.at(2.1)['state']['highlights'],[],'no stale extrapolation after last observation')


if __name__=='__main__':unittest.main()
