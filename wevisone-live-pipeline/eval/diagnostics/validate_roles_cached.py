"""One cached dev role pass: PP-OCR records, precise crops, text-only categories."""
import base64
import json
import os
import signal
import sys
import time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.cloud.modal_worker import app, Vision
from assistant.cloud.budget import budget
if __name__ == '__main__':
    folder = ROOT / 'runtime/refactor2/cached-roles'
    if (folder / 'started.json').exists():
        raise RuntimeError('cache pass already started')
    budget(folder, 'R2 cached dev role validation', [60, 220], ['all readable cached tracks once', 'first error/OOM', '295s wall'], cost=[0.02, 0.1], gpu='single A10G co-resident BF16')
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('295s wall')))
    signal.alarm(295)
    (folder / 'started.json').write_text(json.dumps(dict(at=time.time())))
    tracks = json.loads((ROOT / 'runtime/refactor2/tracks/evaluation-export.json').read_text())['tracks']
    ocr = json.loads((ROOT / 'runtime/refactor/p1-cpu/ocr-cache.json').read_text())
    texts = list(dict.fromkeys((o['text'] for f in ocr for o in f['result']['texts'] if len(o['text']) >= 2)))
    jobs = json.loads((ROOT / 'runtime/refactor2/cached-jobs.json').read_text())
    results = []
    os.chdir(ROOT.parent)
    with app.run():
        (folder / 'app.json').write_text(json.dumps(dict(app_id=app.app_id)))
        v = Vision()
        v.warmup.remote()
        coarse = v.classify.remote(texts)
        (folder / 'coarse.json').write_text(json.dumps(coarse, ensure_ascii=False, indent=2))
        for start in range(0, len(jobs), 4):
            group = [dict(j, jpeg=base64.b64decode(j['jpeg'])) for j in jobs[start:start + 4]]
            r = v.understand_batch.remote(group)
            results.append(r)
            (folder / 'precise.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))
            print('precise', min(len(jobs), start + 4), 'gpu_s', r['gpu_seconds'], flush=True)
    signal.alarm(0)
