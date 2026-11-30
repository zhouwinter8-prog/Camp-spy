"""Cache-only arrival replay. Targets affect reporting, never scheduling."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assistant.scheduling.queue import TrackScheduler, SchedulerConfig
from eval.diagnostics.evaluate import stats, coarse_match
from assistant.perception.tracking import text_similarity

def simulate(tracks, estimates, truth, config=None):
    events = []
    s = TrackScheduler(config, event=lambda k, p: events.append(dict(type=k, **p)), estimate=estimates)
    arrivals = sorted([t for t in tracks if t['first_readable'] is not None], key=lambda t: t['first_readable'])
    i = 0
    now = 0.0
    finishes = []
    next_done = None
    busy = []
    max_queue = 0
    while i < len(arrivals) or s.pending or busy:
        if now > 300:
            break
        if busy and now >= next_done - 1e-08:
            results = [dict(track_id=item['track']['track_id'], entity=dict(status='verified')) for item in busy]
            for item in busy:
                finishes.append(dict(track_id=item['track']['track_id'], readable=item['track']['first_readable'], finished=now, latency=now - item['track']['first_readable']))
            s.complete(results, estimates[len(busy)], now)
            busy = []
        while i < len(arrivals) and arrivals[i]['first_readable'] <= now + 1e-08:
            t = arrivals[i]
            relevance = max((text_similarity(o['text'], '想喝奶茶 找厕所') for o in t['texts']), default=0)
            s.offer(t, now, relevance)
            i += 1
        max_queue = max(max_queue, len(s.pending))
        if not busy:
            busy = s.take(now)
            if busy:
                next_done = now + estimates[len(busy)]
        next_events = [now + 0.05]
        if i < len(arrivals):
            next_events.append(arrivals[i]['first_readable'])
        if busy:
            next_events.append(next_done)
        now = min((x for x in next_events if x > now + 1e-09))
    target_rows = []
    for g in truth['objects']:
        if g['id'] not in truth.get('reminder_target_ids', []):
            continue
        relevant = [t for t in tracks if t['first_readable'] is not None and any((abs(v['source_ts'] - f['source_ts']) < 0.26 and coarse_match(v['box'], f['box']) for v in t['views'] for f in g['frames'])) and (t['kind'] == g.get('kind', 'text'))]
        done = [r for r in finishes if r['track_id'] in {t['track_id'] for t in relevant} and r['readable'] >= g['first_readable'] - 0.5]
        target_rows.append(dict(target=g['id'], first_readable=g['first_readable'], latency=min((r['finished'] - g['first_readable'] for r in done), default=None), note='queue-only estimate; detection/identity correctness not assumed'))
    return dict(config=s.config.__dict__, mean_load=len(arrivals) / 40 * estimates[4] / 4, latency=stats([f['latency'] for f in finishes]), max_queue=max_queue, remaining=len(s.pending), deferred=len(s.deferrals), finishes=finishes, targets=target_rows, events=events)
if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    data = json.loads((root / 'runtime/refactor/p1-tracks/evaluation-export.json').read_text())
    truth = json.loads((root / 'eval/ground_truth.draft.json').read_text())
    bench = json.loads(Path(sys.argv[1]).read_text())
    one = sum((r['gpu_seconds'] for r in bench['single'])) / len(bench['single'])
    four = bench['batch4']['gpu_seconds']
    est = {n: one + (four - one) * (n - 1) / 3 for n in range(1, 5)}
    result = simulate(data['tracks'], est, truth)
    result['estimated_gpu_seconds'] = est
    Path(sys.argv[2]).write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k not in ['events', 'finishes']}, ensure_ascii=False, indent=2))
