"""One bounded, uniform dev-frame fallback probe, only after CPU failure."""
import json
import os
import signal
import time
from pathlib import Path
from assistant.cloud.modal_worker import app, Vision
from assistant.cloud.budget import budget
ROOT = Path(__file__).resolve().parent
if __name__ == '__main__':
    folder = ROOT / 'runtime/refactor/p4-grounding'
    if (folder / 'started.json').exists():
        raise RuntimeError('already probed')
    budget(folder, 'P4 fallback uniform grounding', [50, 180], ['14 uniform cached dev frames once', 'first failure', '295s wall'], cost=[0.02, 0.09], gpu='single A10G BF16')
    (folder / 'started.json').write_text(json.dumps(dict(at=time.time())))
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('295s wall')))
    signal.alarm(295)
    frames = json.loads((ROOT / 'runtime/refactor/p1-cpu/ocr-cache.json').read_text())[::6]
    os.chdir(ROOT.parent)
    results = []
    with app.run():
        (folder / 'app.json').write_text(json.dumps(dict(app_id=app.app_id)))
        v = Vision()
        v.warmup.remote()
        for f in frames:
            result = v.ground.remote(Path(f['frame_path']).read_bytes(), ['restroom sign'])
            results.append(dict(frame_id=f['frame_id'], source_ts=f['source_ts'], **result))
            (folder / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))
            print(f['source_ts'], result['objects'], result['gpu_seconds'], flush=True)
    signal.alarm(0)
