"""Cache-only GPU capacity estimate. Never starts Modal or evaluates video.

The old run's precise batch timings include its internal text classification;
that component cannot honestly be separated without new instrumentation.
"""
import json, math, sqlite3, statistics
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def estimate():
    folder = ROOT / 'runtime/native-tasks/live'
    data = json.loads((folder / 'evaluation-export.json').read_text())
    with sqlite3.connect(folder / 'memory.sqlite') as connection:
        def events(kind):
            return [json.loads(row[0]) for row in connection.execute(
                'SELECT payload FROM events WHERE type=?', (kind,))]
        batches = events('schedule_batch_complete')
        grounds = events('grounding')
        scans = len(events('cpu_scan'))
        frames = len(events('frame_received'))
        coarse_items = len(events('coarse_classified'))
    precise_s = sum(b['gpu_seconds'] for b in batches)
    ground_s = sum(g['gpu_seconds'] for g in grounds)
    coarse_s = data['gpu_seconds'] - precise_s - ground_s
    expansion = frames / scans
    precise_jobs = sum(len(b['track_ids']) for b in batches)
    expected_jobs = math.ceil(precise_jobs * expansion)
    ground_count = math.ceil(len(grounds) * 1.5)
    ground_estimate = ground_count * ground_s / len(grounds)
    coarse_estimate = coarse_s * expansion
    preserved_batch_estimate = precise_s * expansion
    singleton_s = [b['gpu_seconds'] for b in batches if len(b['track_ids']) == 1]
    singleton_estimate = expected_jobs * statistics.mean(singleton_s)
    lower = preserved_batch_estimate + coarse_estimate + ground_estimate
    conservative = singleton_estimate + coarse_estimate + ground_estimate
    return dict(
        status='capacity_not_cleared_no_cloud_run', baseline_commit='fcd6c8a',
        input_wall_s=60, required_utilization_lt=.8, limit_gpu_s=48,
        sources=['runtime/native-tasks/live/evaluation-export.json',
                 'runtime/native-tasks/live/memory.sqlite'],
        observed=dict(frames=frames, scans=scans, tracks=len(data['tracks']),
                      precise_jobs=precise_jobs, precise_batches=len(batches),
                      precise_including_internal_classifier_s=precise_s,
                      external_coarse_items=coarse_items, external_coarse_s=coarse_s,
                      ground_count=len(grounds), ground_s=ground_s,
                      singleton_batch_s=singleton_s),
        assumptions=[
            'Expand cached scanned workload by 80/67 to cover all input frames.',
            'Grounding is unbounded/latest-only in old code: scale observed count '
            'by wall duration 1.5; this is a projection, not a guaranteed upper bound.',
            'Optimistic: retain old batch efficiency. Conservative sensitivity: '
            'precise jobs execute singly at observed mean singleton latency.',
            'Slower-arrival batching is not measured by the controlled baseline yet; '
            'neither estimate is a measured outcome or a statistical confidence interval.',
            'No arbitrary safety multiplier; latency and job count come from cache.',
        ],
        projected=dict(precise_jobs=expected_jobs, ground_count=ground_count,
                       external_coarse_items=math.ceil(coarse_items * expansion),
                       external_coarse_s=coarse_estimate, ground_s=ground_estimate,
                       precise_preserved_batches_s=preserved_batch_estimate,
                       precise_singleton_s=singleton_estimate,
                       total_preserved_batches_s=lower,
                       headroom_preserved_batches_s=48-lower,
                       total_singleton_s=conservative),
        decision=dict(cloud_runs_started=0,
                      optimistic_passes=lower < 48,
                      conservative_passes=conservative < 48,
                      reason='The estimate spans the mandatory 48 GPU-second gate; '
                      'capacity is not demonstrated. Report before running, '
                      'as SLOW15-FIX.md requires.'),
        limitations=[
            'Precise includes internal classifier time; only external coarse and '
            'grounding are separately recoverable in old logs.',
            'No controlled slow baseline result yet. This does not establish that '
            'slowing itself worsens accuracy or that actual demand must exceed 48s.',
            'Refactor repairs and two new live video runs have not been performed.',
        ])

if __name__ == '__main__':
    result = estimate()
    output = ROOT / 'runtime/slow15-fix/preflight.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))
