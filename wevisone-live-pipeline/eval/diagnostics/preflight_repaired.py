"""Cache-only estimate using measured slow batching and generic icon admission."""
import json
import sqlite3
from pathlib import Path
from PIL import Image
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.intents.realtime_policy import changed, IconBudget
p = ROOT / 'runtime/slow15-fix/baseline'
c = sqlite3.connect(p / 'memory.sqlite')

def events(k):
    return [json.loads(r[0]) for r in c.execute('select payload from events where type=?', (k,))]
frames = events('frame_received')
previous = None
triggers = []
for f in frames:
    with Image.open(f['frame_path']) as im:
        current = im.convert('L').resize((64, 36))
    if changed(previous, current):
        triggers.append(f['source_ts'])
    previous = current
batches = events('schedule_batch_complete')
precise = sum((b['gpu_seconds'] for b in batches))
total = json.loads((p / 'evaluation-export.json').read_text())['gpu_seconds']
ground = sum((g['gpu_seconds'] for g in events('grounding')))
coarse = total - precise - ground
icon = 60 * 0.3
result = dict(method='Measured slow baseline batch workload retained; no credit for expiry or dedup savings; reserve full 30% for icons.', cached_frames=len(frames), cached_scans=len(events('cpu_scan')), precise_jobs=sum((len(b['track_ids']) for b in batches)), precise_batches=len(batches), visual_change_frames=triggers, projected_precise_including_internal_classifier_s=precise, projected_external_classifier_s=coarse, projected_icon_s=icon, total_gpu_s=precise + coarse + icon, limit_gpu_s=48, passes=precise + coarse + icon < 48, limitations=['Estimate, not a hard runtime upper bound: menu randomization, changed batch composition and GPU latency can vary.', '30% is a rolling admission target; one unexpectedly long icon call may overshoot.', 'No new video inference; no held-out video accessed.'])
(ROOT / 'runtime/slow15-fix/repaired-preflight.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
print(json.dumps(result, ensure_ascii=False, indent=2))
