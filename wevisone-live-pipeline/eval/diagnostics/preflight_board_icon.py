"""Cached causal admissions and measured conservative GPU capacity; no inference."""
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.perception.board_icon import BoardPolicy
p = ROOT / 'runtime/slow15-fix/repaired'
data = json.load(open(p / 'evaluation-export.json'))
tracks = {t['track_id']: t for t in data['tracks']}
policy = BoardPolicy()
admissions = []
for c in data['classifications']:
    if c.get('stage') != 'precise':
        continue
    t = tracks[c['track_id']]
    v = next((v for v in t['views'] if v['frame_id'] == c['view']['frame_id']))
    ts = v['source_ts']
    causal = {k: dict(a, views=[v for v in a['views'] if v['source_ts'] <= ts]) for k, a in tracks.items()}
    causal = {k: a for k, a in causal.items() if a['views']}
    ct = causal[t['track_id']]
    view, bid, ask = policy.prepare(ct, v, causal, c.get('classification'))
    if ask:
        policy.commit(bid, view)
        admissions.append(dict(track_id=t['track_id'], board_id=bid, source_ts=ts, box=view['box']))
diag = json.load(open(ROOT / 'runtime/board-icon/diagnostic-retry/crop-results.json'))
slot = diag['gpu_seconds'] / 10
base = data['gpu_seconds']
extra = len(admissions) * slot * 1.5
total = base + extra
out = dict(baseline_gpu_seconds=base, question_slots=len(admissions), admissions=admissions, measured_seconds_per_slot=slot, uncertainty_multiplier=1.5, extra_gpu_seconds=extra, estimated_gpu_seconds=total, threshold=48, passes=total < 48, notes=['Retains all previous blind-scan GPU cost as reserve; no credit claimed for suppression.', 'Existing precise workload retained; icon slots cost average diagnostic slot +50%; not a hard runtime upper bound.'])
path = ROOT / 'runtime/board-icon/preflight.json'
path.write_text(json.dumps(out, ensure_ascii=False, indent=2))
print(json.dumps(out, ensure_ascii=False, indent=2))
