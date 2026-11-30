"""P1: one CPU-only pass on 80 frames. No Vision calls, no GPU allocation."""
import asyncio
import json
import signal
import time
import os
from pathlib import Path
from assistant.cloud.modal_worker import app, Screen
from assistant.cloud.budget import budget, billing
ROOT = Path(__file__).resolve().parent
DEST = ROOT / 'runtime/refactor/p1-cpu'

def main():
    if (DEST / 'started.json').exists():
        raise RuntimeError('P1 one-pass cache already started; never overwrite/retry video OCR')
    budget(DEST, 'P1 one CPU OCR pass', [40, 100], ['80 frames cached', 'first failure', '295s wall'], gpu=False, cpu=2, memory_mib=2048, cost=[0.003, 0.025])
    before = asyncio.run(billing(DEST, filename='billing-before.json'))
    if float(before['summary'].get('billed_cost', 0)) > 0:
        raise RuntimeError('Existing free allowance needs confirmation; no spending')
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('295 second hard session deadline')))
    signal.alarm(295)
    os.chdir(ROOT.parent)
    started = time.time()
    rows = []
    (DEST / 'started.json').write_text(json.dumps(dict(started_at=started)))
    app_id = None
    try:
        with app.run():
            app_id = app.app_id
            (DEST / 'app.json').write_text(json.dumps(dict(app_id=app_id)))
            engine = Screen()
            engine.warmup.remote()
            frames = sorted((ROOT / 'runtime/refactor/frames').glob('*.jpg'))
            assert len(frames) == 80
            for offset in range(0, 80, 8):
                batch = frames[offset:offset + 8]
                t = time.time()
                results = engine.scan_many.remote([p.read_bytes() for p in batch])
                for p, result in zip(batch, results):
                    rows.append(dict(frame_id=int(p.stem), source_ts=(int(p.stem) - 1) / 2, frame_path=str(p), result=result))
                (DEST / 'ocr-cache.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2))
                print('cached', len(rows), 'batch_s', round(time.time() - t, 3), flush=True)
    finally:
        signal.alarm(0)
        (DEST / 'finished.json').write_text(json.dumps(dict(finished_at=time.time(), elapsed=time.time() - started, cached_frames=len(rows))))
        if app_id:
            print('billing', asyncio.run(billing(DEST, app_id))['app_cost_usd'], flush=True)
if __name__ == '__main__':
    main()
