import unittest
from assistant.scheduling.queue import TrackScheduler, SchedulerConfig

def track(tid, quality=100):
    v = dict(box=[0, 0, 100, 50], confidence=0.9, quality=quality)
    return dict(track_id=tid, first_readable=0, t_first=0, t_last=1, status='active', best_view=v, first_readable_view=v)

class SchedulerTests(unittest.TestCase):

    def test_unfamiliar_track_is_not_filtered_and_intent_track_goes_first(self):
        s = TrackScheduler()
        s.offer(track('unknown'), 0, 0)
        s.offer(track('relevant'), 0, 1)
        batch = s.take(0)
        self.assertEqual(batch[0]['track']['track_id'], 'relevant')
        self.assertEqual(len(batch), 2)

    def test_only_one_uncertain_upgrade_and_only_on_improved_view(self):
        s = TrackScheduler()
        t = track('x')
        s.offer(t, 0)
        s.take(0)
        s.complete([dict(track_id='x', entity=dict(status='uncertain'))], 1, 1)
        self.assertFalse(s.offer(track('x', 120), 1))
        self.assertTrue(s.offer(track('x', 200), 1))
        s.take(2)
        s.complete([dict(track_id='x', entity=dict(status='uncertain'))], 1, 3)
        self.assertFalse(s.offer(track('x', 1000), 4))

    def test_gpu_seconds_limit_retains_work_instead_of_dropping(self):
        s = TrackScheduler(SchedulerConfig(gpu_seconds_per_minute=6, burst_seconds=3, batch_size=1), estimate={1: 2})
        s.offer(track('x'), 0)
        s.offer(track('y'), 0)
        s.take(0)
        s.complete([dict(track_id='x', entity=dict(status='verified'))], 2, 2)
        self.assertEqual(s.take(2), [])
        self.assertIn('y', s.pending)
        self.assertEqual(len(s.take(20)), 1)
