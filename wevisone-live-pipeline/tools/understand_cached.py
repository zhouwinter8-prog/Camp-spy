"""One cached track pass, optional one uncertain quality upgrade. Bounded GPU."""
import base64
import json
import os
import signal
import time
import sys
from pathlib import Path
from assistant.cloud.modal_worker import app, Vision
from assistant.cloud.budget import budget
ROOT = Path(__file__).resolve().parent

def run(input_file, dest):
    dest = Path(dest).resolve()
    if (dest / 'started.json').exists():
        raise RuntimeError('Already started; do not rerun cached inference')
    budget(dest, 'P3 cached track memory pass', [60, 150], ['all readable tracks + at most one uncertain upgrade', 'first failure', '295s wall'], gpu='single A10G', model='4B BF16', cost=[0.02, 0.09])
    records = json.loads(Path(input_file).read_text())
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('hard wall limit')))
    signal.alarm(295)
    os.chdir(ROOT.parent)
    start = time.time()
    (dest / 'started.json').write_text(json.dumps(dict(started_at=start)))
    results = []
    try:
        with app.run():
            (dest / 'app.json').write_text(json.dumps(dict(app_id=app.app_id)))
            v = Vision()
            v.warmup.remote()
            pending = [dict(record=r, upgrade=False) for r in records]
            while pending:
                group = pending[:4]
                pending = pending[4:]
                jobs = []
                for entry in group:
                    job = entry['record']['upgrade' if entry['upgrade'] else 'primary'].copy()
                    job['jpeg'] = base64.b64decode(job['jpeg'])
                    jobs.append(job)
                result = v.understand_batch.remote(jobs)
                for entry, r in zip(group, result['results']):
                    record = entry['record']
                    view = record['track']['best_view' if entry['upgrade'] else 'first_readable_view']
                    results.append(dict(track_id=r['track_id'], view=view, entity=r['entity'], upgrade=entry['upgrade'], batch_gpu_seconds=result['gpu_seconds'] / len(group), calls=result['calls']))
                    if r['entity']['status'] == 'uncertain' and (not r['entity'].get('reflection')) and record['can_upgrade'] and (not entry['upgrade']):
                        pending.append(dict(record=record, upgrade=True))
                (dest / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))
                print('understood', len(results), 'remaining', len(pending), 'batch_s', result['gpu_seconds'], flush=True)
    finally:
        signal.alarm(0)
        (dest / 'finished.json').write_text(json.dumps(dict(elapsed_s=time.time() - start, results=len(results))))
if __name__ == '__main__':
    run(sys.argv[1], sys.argv[2])
