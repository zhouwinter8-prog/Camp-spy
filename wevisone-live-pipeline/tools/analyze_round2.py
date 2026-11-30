"""Read-only round-two metrics; no inference or video replay."""
import json
from pathlib import Path
import sqlite3
import statistics
import sys
from measure import metrics

def distribution(values):
    if not values:
        return dict(n=0, median=None, p90=None)
    values = sorted(values)
    index = (len(values) - 1) * 0.9
    lo = int(index)
    hi = min(lo + 1, len(values) - 1)
    return dict(n=len(values), median=statistics.median(values), p90=values[lo] + (values[hi] - values[lo]) * (index - lo), max=max(values))

def analyze(root):
    db = sqlite3.connect(root / 'memory.sqlite')
    db.row_factory = sqlite3.Row
    ev = [dict(r) for r in db.execute('select * from events order by id')]
    by = lambda kind: [dict(json.loads(e['payload']), event_at=e['at']) for e in ev if e['type'] == kind]
    scans = by('cpu_scan')
    results = by('inference_complete')
    starts = by('verification_start')
    acks = by('display_ack')
    alerts = by('alert')
    data = dict(run=str(root), metrics=metrics(root), keyframes=len(by('frame_selected')), cpu_scan=distribution([s['result']['finished_at'] - s['result']['started_at'] for s in scans]), cpu_rpc=distribution([s['rpc_s'] for s in scans]), gpu=distribution([r['result']['finished_at'] - r['result']['started_at'] for r in results]), gpu_rpc=distribution([r['available'] - next((s['started'] for s in starts if s['frame_id'] == r['frame_id'])) for r in results]), gpu_queue_wait=distribution([s['started'] - next((c['available'] for c in scans if c['frame_id'] == s['frame_id'])) for s in starts]), gpu_requests=len(starts), icon_fallback_requests=sum((s['fallback'] for s in starts)), text_candidate_frames=sum((bool(s['candidates']) for s in scans)), verified=[dict(r) for r in db.execute('select * from observations where verified=1')], alerts=[])
    for a in alerts:
        r = next((r for r in results if r['frame_id'] == a['frame_id']))
        ack = next((ack for ack in acks if ack['frame_id'] == a['frame_id']), None)
        data['alerts'].append(dict(**a, input_to_alert_s=a['created'] - r['received'], input_to_native_s=ack['displayed_at'] - r['received'] if ack else None))
    intervals = [(s['started'], next((r['available'] for r in results if r['frame_id'] == s['frame_id']), s['started'])) for s in starts]
    data['scans_completed_while_gpu_busy'] = sum((any((a < c['available'] < b for a, b in intervals)) for c in scans))
    data['scan_source_times'] = [c['source_ts'] for c in scans]
    data['cpu_candidates'] = [dict(source_ts=c['source_ts'], candidates=c['candidates']) for c in scans if c['candidates']]
    (root / 'round2-metrics.json').write_text(json.dumps(data, ensure_ascii=False, indent=2))
    return data
if __name__ == '__main__':
    print(json.dumps(analyze(Path(sys.argv[1])), ensure_ascii=False, indent=2))
