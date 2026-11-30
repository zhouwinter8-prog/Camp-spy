"""Read-only comparison of the single run with the frozen native baseline."""
import json
import sys
import sqlite3
import statistics
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.diagnostics.two_stage import evaluate_two_stage
from eval.diagnostics.evaluate import coarse_match
truth = json.loads((ROOT / 'eval/ground_truth.draft.json').read_text())
truth['reminder_target_ids'] = ['yoshinoya', 'nayuki', 'restroom']

def stats(a):
    a = sorted(a)
    return dict(n=len(a), p50=statistics.median(a) if a else None, p90=a[min(len(a) - 1, int((len(a) - 1) * 0.9 + 0.5))] if a else None)

def measure(folder, scale):
    data = json.loads((folder / 'evaluation-export.json').read_text())
    if not data.get('tracks'):
        return dict(status='not executed: warmup timeout; 0 input frames', metrics=None)
    r = evaluate_two_stage(data, truth)['two_stage']
    db = sqlite3.connect(folder / 'memory.sqlite')
    events = [(at, kind, json.loads(p)) for at, kind, p in db.execute('SELECT at,type,payload FROM events')]
    db.close()
    waits = [p['wait_s'] for _, kind, p in events if kind == 'gpu_dispatch']
    if not waits:
        waits = [p['wait_s'] for _, kind, p in events if kind == 'schedule_started']
    tracks = {t['track_id']: t for t in data['tracks']}
    camera = [p for _, kind, p in events if kind == 'camera_displayed']
    highlights = {}
    for g in truth['objects']:
        if g['id'] not in truth['reminder_target_ids']:
            continue
        found = []
        for p in camera:
            ts = p.get('source_ts')
            ids = p.get('highlight_ids', [])
            if ts is None:
                continue
            tf = next((f for f in g['frames'] if abs(f['source_ts'] - ts) < 0.26), None)
            if not tf:
                continue
            for tid in ids:
                eligible = [v for v in tracks.get(tid, {}).get('views', []) if 0 <= ts - v['source_ts'] <= 1.5]
                if eligible and coarse_match(eligible[-1]['box'], tf['box']):
                    found.append(ts)
        highlights[g['id']] = found
    for t in r['targets']:
        for stage in ['hint', 'confirm']:
            t[stage]['wall_latency_s'] = None if t[stage]['latency_s'] is None else t[stage]['latency_s'] * scale
            t[stage]['wall_at_s'] = None if t[stage]['at'] is None else t[stage]['at'] * scale
        t['wall_departure'] = t['last_visible'] * scale
        t['current_frame_highlights'] = highlights[t['id']]
    return dict(scale=scale, two_stage=r, gpu_wait=stats(waits), gpu_wait_scope='all dispatched coarse/precise/ground' if any((k == 'gpu_dispatch' for _, k, _ in events)) else 'precise only; baseline lacked other queue timestamps', scans=sum((k == 'cpu_scan' for _, k, _ in events)), scan_skips=sum((k == 'perception_downsample' for _, k, _ in events)), frames=sum((k == 'frame_received' for _, k, _ in events)), camera_receipts=len(camera), highlight_receipts=sum((bool(p.get('highlight_ids')) for p in camera)), ground_frames=[p['source_ts'] for _, k, p in events if k == 'grounding'], coarse_classifications=sum((k == 'coarse_classified' for _, k, _ in events)), gpu_seconds=data['gpu_seconds'], gpu_requests=data['gpu_requests'])
out = dict(status='draft truth', baseline=measure(ROOT / 'runtime/native-tasks/live', 1), slow15=measure(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'runtime/slow15/live', 1.5))
(ROOT / 'runtime/slow15/comparison.json').write_text(json.dumps(out, ensure_ascii=False, indent=2))
print(json.dumps(out['slow15'], ensure_ascii=False, indent=2))
