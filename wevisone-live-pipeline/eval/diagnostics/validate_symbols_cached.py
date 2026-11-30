"""Bounded cached symbol transcription and OCR mirror-check smoke test."""
import base64
import json
import os
import signal
import sys
import time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.cloud.modal_worker import app, Vision, Screen
from assistant.cloud.budget import budget
folder = ROOT / 'runtime/refactor2/cached-symbols'
if (folder / 'started.json').exists():
    raise RuntimeError('already started')
budget(folder, 'R2 cached symbol/OCR checks', [45, 180], ['cached grounding proposals once', 'three uniform CPU frames', 'first error', '295s wall'], cost=[0.015, 0.07])
signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('295s')))
signal.alarm(295)
(folder / 'started.json').write_text(json.dumps(dict(at=time.time())))
jobs = json.loads((ROOT / 'runtime/refactor2/cached-symbol-jobs.json').read_text())
frames = json.loads((ROOT / 'runtime/refactor/p1-cpu/ocr-cache.json').read_text())[::30]
os.chdir(ROOT.parent)
with app.run():
    (folder / 'app.json').write_text(json.dumps(dict(app_id=app.app_id)))
    cpu = Screen().scan_many.remote([Path(f['frame_path']).read_bytes() for f in frames])
    (folder / 'cpu.json').write_text(json.dumps(cpu, ensure_ascii=False))
    v = Vision()
    v.warmup.remote()
    results = []
    for n in range(0, len(jobs), 4):
        r = v.understand_batch.remote([dict(j, jpeg=base64.b64decode(j['jpeg'])) for j in jobs[n:n + 4]])
        results.append(r)
        (folder / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))
        print('symbols', n + len(r['results']), 'gpu_s', r['gpu_seconds'], flush=True)
signal.alarm(0)
