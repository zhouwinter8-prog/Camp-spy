import base64
import json
import os
import signal
import time
import subprocess
from pathlib import Path
from assistant.cloud.modal_worker import app, Vision
from assistant.cloud.budget import budget
ROOT = Path(__file__).resolve().parent
DEST = ROOT / 'runtime/refactor/p2-combined-benchmark'

def main():
    if (DEST / 'started.json').exists():
        raise RuntimeError('Benchmark already started')
    budget(DEST, 'P2 combined-prompt throughput benchmark', [45, 110], ['four single crops + same batch4', 'first failure', '295s wall'], gpu='single A10G', model='4B BF16', cost=[0.015, 0.06])
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('hard wall limit')))
    signal.alarm(295)
    os.chdir(ROOT.parent)
    start = time.time()
    (DEST / 'started.json').write_text(json.dumps(dict(started_at=start)))
    try:
        with app.run():
            (DEST / 'app.json').write_text(json.dumps(dict(app_id=app.app_id)))
            v = Vision()
            v.warmup.remote()
            jobs = json.loads((ROOT / 'runtime/refactor/p2-benchmark-jobs.json').read_text())
            for j in jobs:
                j['jpeg'] = base64.b64decode(j['jpeg'])
            single = []
            for j in jobs:
                single.append(v.understand_batch.remote([j]))
                print('single', single[-1]['gpu_seconds'], flush=True)
            batch = v.understand_batch.remote(jobs)
            print('batch4', batch['gpu_seconds'], flush=True)
            (DEST / 'results.json').write_text(json.dumps(dict(single=single, batch4=batch), ensure_ascii=False, indent=2))
    finally:
        signal.alarm(0)
        (DEST / 'finished.json').write_text(json.dumps(dict(elapsed_s=time.time() - start)))
if __name__ == '__main__':
    main()
