"""Prepare saved crops with causal region rules; never starts inference."""
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.perception.board_icon import board_candidate, board_view
from assistant.perception.crops import crop_job
p = ROOT / 'runtime/slow15-fix/repaired'
tracks = {t['track_id']: t for t in json.load(open(p / 'evaluation-export.json'))['tracks']}
out = ROOT / 'runtime/board-icon/offline'
out.mkdir(parents=True, exist_ok=True)
manifest = []
classifications = json.load(open(p / 'evaluation-export.json'))['classifications']
for c in classifications:
    if c.get('stage') != 'precise':
        continue
    tid = c['track_id']
    t = tracks[tid]
    saved = c['view']
    v = next((v for v in t['views'] if v['frame_id'] == saved['frame_id']))
    history = dict(t, views=[x for x in t['views'] if x['source_ts'] <= v['source_ts']])
    if tid not in ['t00018', 't00024', 't00027'] and (not board_candidate(history, c.get('classification'))):
        continue
    bv = board_view(history, v, tracks)
    job = crop_job(t, bv)
    target = out / (tid + '.jpg')
    target.write_bytes(job['jpeg'])
    manifest.append(dict(track_id=tid, old_box=v['box'], new_box=bv['box'], source_ts=v['source_ts'], board_members=bv['board_members'], crop=str(target), candidate=board_candidate(history, c.get('classification')), view=bv))
(out / 'regions.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
print([(m['track_id'], m['old_box'], m['new_box']) for m in manifest])
