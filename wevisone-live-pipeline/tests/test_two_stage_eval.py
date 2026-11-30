import unittest
from eval.diagnostics.two_stage import evaluate_two_stage

class DepartureEval(unittest.TestCase):

    def test_partial_identity_separate_from_full_transcription_and_wrong_position(self):
        truth = dict(status='draft', confirmed_by_user=False, reminder_target_ids=['target'], objects=[dict(id='target', canonical_name='陌生新店的茶', category='奶茶店', level='must', kind='text', first_readable=1.0, frames=[dict(frame_id=1, source_ts=1.0, box=[100, 100, 200, 150]), dict(frame_id=2, source_ts=2.0, box=[100, 100, 200, 150])])])
        tracks = [dict(track_id='a', kind='text', views=[dict(source_ts=1.0, box=[100, 100, 200, 150])])]
        alert = dict(stage='confirm', category='奶茶店', canonical_name='陌生新店', track_ids=['a'], source_ts=1.0, hud_source_ts=1.5)
        data = dict(tracks=tracks, entities=[], alerts=[alert], gpu_calls=0, gpu_requests=0, gpu_seconds=0, native_hud=True)
        r = evaluate_two_stage(data, truth)['two_stage']
        self.assertTrue(r['targets'][0]['confirm']['before_departure'])
        self.assertFalse(r['targets'][0]['exact_confirmation_before_departure'])
        self.assertEqual(r['wrong_confirmations'], 0)
        data['tracks'][0]['views'][0]['box'] = [700, 400, 800, 450]
        r = evaluate_two_stage(data, truth)['two_stage']
        self.assertFalse(r['targets'][0]['confirm']['before_departure'])
        self.assertEqual(r['wrong_confirmations'], 1)
