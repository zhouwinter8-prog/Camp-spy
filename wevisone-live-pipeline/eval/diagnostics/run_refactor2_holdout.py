"""One frozen, paced pass over four held-out clips. No native HUD: latency N/A."""
import hashlib
import json
import signal
import sys
import threading
import time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.pipeline import Pipeline
from assistant.input.server import ModalBackend
from assistant.cloud.budget import budget
folder = ROOT / 'runtime/refactor2/holdout-run'
if (folder / 'started.json').exists():
    raise RuntimeError('holdout may run only once; no tuning')
freeze = json.loads((ROOT / 'eval/frozen2.json').read_text())
for name, digest in freeze['sha256'].items():
    if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
        raise RuntimeError('source changed after freeze: ' + name)
budget(folder, 'R3 frozen two-stage heldout four paced 30s clips', [160, 285], ['four clips once', 'first error', '295s total wall'], gpu='single A10G BF16', cost=[0.05, 0.16])
(folder / 'started.json').write_text(json.dumps(dict(at=time.time())))
signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('holdout295s')))
signal.alarm(295)
backend = ModalBackend(folder)

class Shared:

    def __getattr__(self, key):
        return getattr(backend, key)

    def close(self):
        pass
try:
    for clip in json.loads((ROOT / 'eval/datasets.json').read_text())['holdout']:
        p = Pipeline(folder / clip['id'], seconds=90, backend=Shared())
        for request in clip['intents']:
            p.command(request)
        t = threading.Thread(target=p.work)
        t.start()
        start = time.monotonic()
        for n, frame in enumerate(sorted((ROOT / 'runtime/refactor/holdout' / clip['id'] / 'frames').glob('*.jpg'))):
            wait = start + n * 0.5 - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            p.submit(frame.read_bytes(), n * 0.5)
        p.mailbox.close()
        t.join(50)
        if t.is_alive():
            p.stop()
            raise RuntimeError('clip drain deadline')
        p.export()
        p.memory.close()
        print(clip['id'], json.dumps(p.snapshot() if False else p.state, ensure_ascii=False), flush=True)
        if p.state['status'] == 'error':
            raise RuntimeError(p.state)
finally:
    backend.close()
    signal.alarm(0)
