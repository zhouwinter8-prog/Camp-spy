import base64
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.perception.crops import crop_job
tracks = json.loads((ROOT / 'runtime/refactor/p1-tracks/evaluation-export.json').read_text())['tracks']
jobs = []
for t in tracks:
    if t['first_readable'] is None:
        continue
    primary = crop_job(t, t['first_readable_view'])
    primary['jpeg'] = base64.b64encode(primary['jpeg']).decode()
    upgrade = crop_job(t)
    upgrade['jpeg'] = base64.b64encode(upgrade['jpeg']).decode()
    jobs.append(dict(track=t, primary=primary, upgrade=upgrade, can_upgrade=t['best_view']['quality'] >= t['first_readable_view']['quality'] * 1.8))
(ROOT / 'runtime/refactor/p3-jobs.json').write_text(json.dumps(jobs, ensure_ascii=False))
