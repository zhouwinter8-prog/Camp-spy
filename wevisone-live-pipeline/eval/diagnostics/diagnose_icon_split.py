"""One bounded saved-crop diagnostic, one A10G, no video run."""
import sys
import json
import time
import signal
import asyncio
import os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.cloud.budget import budget, billing
folder = ROOT / 'runtime/icon-split/diagnostic'
if (folder / 'started.json').exists():
    raise RuntimeError('Single diagnostic already started')
budget(folder, 'split icon crops and two-vote text diagnostic', [65, 180], ['one saved-crop batch', 'one cached text evaluation', 'wall stop at220s', 'no video input'], cost=[0.02, 0.09], estimated_gpu_s=18, gpu='one A10G BF16; no extra models')
(folder / 'started.json').write_text(json.dumps(dict(at=time.time())))
signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('220s diagnostic wall')))
signal.alarm(220)
os.chdir(ROOT.parent)
from assistant.cloud.modal_worker import app, Vision
regions = json.loads((ROOT / 'runtime/icon-split/offline/manifest.json').read_text())
jobs = [dict(track_id=r['track_id'] + '-' + str(i), kind='object', jpeg=Path(c['path']).read_bytes()) for r in regions for i, c in enumerate(r['candidates'])]
app_id = None
try:
    with app.run():
        app_id = app.app_id
        (folder / 'modal-app.json').write_text(json.dumps(dict(app_id=app_id, started_at=time.time())))
        engine = Vision()
        engine.warmup.remote()
        result = engine.gpu_batch.remote(jobs, [])
        (folder / 'crop-results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
        cases = json.loads((ROOT / 'runtime/slow15-fix/repaired/text-evaluation.json').read_text())['cases']
        scores = engine.classify_eval.remote([x['text'] for x in cases])
        (folder / 'text-evaluation.json').write_text(json.dumps(dict(dev_count=24, cases=cases, result=scores), ensure_ascii=False, indent=2))
finally:
    signal.alarm(0)
    (folder / 'finished.json').write_text(json.dumps(dict(at=time.time(), app_id=app_id)))
    if app_id:
        import subprocess
        r = subprocess.run([str(Path.home() / '.local/share/uv/tools/modal/bin/modal'), 'app', 'stop', '--yes', app_id], capture_output=True, text=True, timeout=20)
        (folder / 'stop-app.log').write_text(r.stdout + r.stderr)
        asyncio.run(asyncio.wait_for(billing(folder, app_id), 25))
