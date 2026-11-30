from assistant.config import CONFIG
'Track work, bounded rereads, deadline-aware batching and GPU-second budget.'
import copy
import math
from dataclasses import dataclass
from assistant.perception.tracking import area
import statistics

def departure_source(track):
    """Causal constant-velocity screen-exit estimate; no clip-specific deadlines."""
    views = sorted(track.get('views') or [dict(track['best_view'], source_ts=track['t_last'])], key=lambda v: v['source_ts'])
    v = views[-1]
    b = v['box']
    times = []
    for k, limit in enumerate(v.get('original_size',(960,540))):
        motions = [(z['box'][k] + z['box'][k + 2] - a['box'][k] - a['box'][k + 2]) / 2 / (z['source_ts'] - a['source_ts']) for a, z in zip(views[-4:], views[-4:][1:]) if z['source_ts'] > a['source_ts']]
        speed = statistics.median(motions) if motions else 0.0
        if abs(speed) > 1:
            distance = limit - b[k] if speed > 0 else b[k + 2]
            times.append(max(0, distance / abs(speed)))
    return v['source_ts'] + min(times, default=6.0)

def deadline_key(track, epoch, scale, enqueued, relevance=0.0):
    return (relevance <= 0.25, departure_source(track), enqueued)

@dataclass(frozen=True)
class SchedulerConfig:
    batch_size: int = CONFIG['scheduler']['batch_size']
    gpu_seconds_per_minute: float = CONFIG['scheduler']['gpu_seconds_per_minute']
    burst_seconds: float = CONFIG['scheduler']['burst_seconds']
    low_priority_delay_s: float = CONFIG['scheduler']['low_priority_delay_s']
    max_batch_wait_s: float = CONFIG['scheduler']['max_batch_wait_s']
    upgrade_quality_ratio: float = CONFIG['scheduler']['upgrade_quality_ratio']

class TrackScheduler:

    def __init__(self, config=None, event=None, estimate=None):
        self.config = config or SchedulerConfig()
        self.event = event or (lambda *_: None)
        self.estimate = estimate or {1: 2.2, 2: 2.6, 3: 3.0, 4: 3.4}
        self.pending = {}
        self.attempts = {}
        self.completed = {}
        self.inflight = {}
        self.tokens = self.config.burst_seconds
        self.clock = None
        self.used_gpu_s = 0.0
        self.deferrals = {}

    def refill(self, now):
        if self.clock is not None:
            self.tokens = min(self.config.burst_seconds, self.tokens + max(0, now - self.clock) * self.config.gpu_seconds_per_minute / 60)
        self.clock = now

    def offer(self, track, now, relevance=0.0):
        tid = track['track_id']
        if track['first_readable'] is None:
            return False
        if tid in self.inflight:
            return False
        attempts = self.attempts.get(tid, 0)
        prior = self.completed.get(tid)
        if attempts:
            if attempts >= 2 or not prior or prior['status'] != 'uncertain' or prior.get('reflection'):
                return False
            if track['best_view']['quality'] < prior['quality'] * self.config.upgrade_quality_ratio:
                return False
        view = track['best_view'] if attempts else track.get('first_readable_view', track['best_view'])
        if tid in self.pending:
            self.pending[tid]['track'] = copy.deepcopy(track)
            self.pending[tid]['view'] = copy.deepcopy(track['best_view'])
            self.pending[tid]['relevance'] = max(relevance, self.pending[tid]['relevance'])
            return False
        self.pending[tid] = dict(track=copy.deepcopy(track), view=copy.deepcopy(view), enqueued_at=now, relevance=max(0, min(1, relevance)), upgrade=bool(attempts))
        self.event('schedule_enqueued', dict(track_id=tid, at=now, first_readable=track['first_readable'], relevance=relevance, upgrade=bool(attempts)))
        return True

    def priority(self, item, now):
        t = item['track']
        v = item['view']
        salience = math.sqrt(area(v['box']) / __import__('math').prod(v.get('original_size',(960,540)))) * (0.25 + 0.75 * v['confidence']) * (1 + min(3, t['t_last'] - t['t_first']) / 3)
        urgency = 1 + min(3, now - item['enqueued_at']) + (2 if t['status'] == 'ended' else 0)
        return (0.15 + 0.85 * item['relevance']) * (0.1 + salience) * urgency

    def take(self, now, realtime_only=False, allowed=None):
        self.refill(now)
        if not self.pending:
            return []
        eligible = [(tid, item) for tid, item in self.pending.items() if (allowed is None or tid in allowed) and (not realtime_only or item['relevance'] > 0.25)]
        if not eligible:
            return []
        ordered = sorted(eligible, key=lambda pair: deadline_key(pair[1]['track'], getattr(self, 'feed_epoch', now), getattr(self, 'playback_scale', 1.0), pair[1]['enqueued_at'], pair[1]['relevance']))
        n = min(self.config.batch_size, len(ordered))
        cost = self.estimate.get(n, self.estimate[max(self.estimate)])
        if self.tokens < cost:
            return []
        overloaded = sum((self.estimate.get(1, 2.2) for _ in ordered)) > self.config.low_priority_delay_s * self.config.batch_size
        chosen = ordered[:n]
        for tid, item in ordered[n:]:
            if overloaded and tid not in self.deferrals:
                self.deferrals[tid] = now
                self.event('schedule_deferred', dict(track_id=tid, at=now, reason='arrival exceeds available GPU throughput', retained=True))
        result = []
        for tid, item in chosen:
            self.pending.pop(tid)
            self.attempts[tid] = self.attempts.get(tid, 0) + 1
            self.inflight[tid] = item
            channel = 'realtime' if item['relevance'] > 0.25 or not overloaded else 'memory'
            self.event('schedule_started', dict(track_id=tid, at=now, channel=channel, priority=self.priority(item, now), wait_s=now - item['enqueued_at'], attempt=self.attempts[tid], deferred_s=now - self.deferrals[tid] if tid in self.deferrals else 0))
            result.append(item)
        self.tokens -= cost
        self.reserved = cost
        return result

    def complete(self, results, gpu_seconds, now):
        self.refill(now)
        self.tokens = min(self.config.burst_seconds, self.tokens + self.reserved - gpu_seconds)
        self.used_gpu_s += gpu_seconds
        for result in results:
            tid = result['track_id']
            item = self.inflight.pop(tid)
            self.completed[tid] = dict(status=result['entity']['status'], reflection=result['entity'].get('reflection', False), quality=item['view']['quality'], finished=now)
        self.event('schedule_batch_complete', dict(at=now, gpu_seconds=gpu_seconds, total_gpu_seconds=self.used_gpu_s, tokens=self.tokens, track_ids=[r['track_id'] for r in results]))
