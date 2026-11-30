"""One bounded scoring diagnostic; threshold selected on dev before heldout scoring."""
import sys
import json
import time
import signal
import asyncio
import os
import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.cloud.budget import budget, billing
from assistant.understanding.text_classifier import score_decision
folder = ROOT / 'runtime/unify/diagnostic-retry'
if (folder / 'started.json').exists():
    raise RuntimeError('Single diagnostic already started')
budget(folder, 'normalized label scoring diagnostic', [65, 220], ['24 dev strings; select thresholds before scoring7heldout', 'one A10G', 'stop at250s'], cost=[0.02, 0.1], estimated_gpu_s=35)
(folder / 'started.json').write_text(json.dumps(dict(at=time.time())))
signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('250s diagnostic wall')))
signal.alarm(250)
os.chdir(ROOT.parent)
from assistant.cloud.modal_worker import app, Vision
cases = json.loads((ROOT / 'runtime/board-icon/diagnostic-retry/text-evaluation.json').read_text())['cases']
app_id = None
try:
    with app.run():
        app_id = app.app_id
        (folder / 'modal-app.json').write_text(json.dumps(dict(app_id=app_id, started_at=time.time())))
        engine = Vision()
        engine.warmup.remote()
        dev = engine.classify_eval.remote([x['text'] for x in cases[:24]])
        (folder / 'dev-raw.json').write_text(json.dumps(dev, ensure_ascii=False, indent=2))
        candidates = []
        for threshold in [0, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6]:
            for margin in [0, 0.01, 0.03, 0.05, 0.1, 0.15, 0.2]:
                decisions = [score_decision(r['label_probabilities'], threshold, margin) for r in dev['results']]
                correct = sum((x['category'] == c['expected'] for x, c in zip(decisions, cases[:24])))
                wrong = sum((x['category'] != '未知' and x['category'] != c['expected'] for x, c in zip(decisions, cases[:24])))
                uncertain = sum((x['category'] == '未知' for x in decisions))
                candidates.append(dict(threshold=threshold, margin=margin, correct=correct, wrong=wrong, uncertain=uncertain))
        chosen = max(candidates, key=lambda x: (x['correct'], -x['wrong'], -x['threshold'], -x['margin']))
        (folder / 'threshold-selection.json').write_text(json.dumps(dict(selected=chosen, candidates=candidates, selected_before_heldout=time.time()), indent=2))
        held = engine.classify_eval.remote([x['text'] for x in cases[24:]])
        (folder / 'heldout-raw.json').write_text(json.dumps(held, ensure_ascii=False, indent=2))
finally:
    signal.alarm(0)
    (folder / 'finished.json').write_text(json.dumps(dict(at=time.time(), app_id=app_id)))
    if app_id:
        r = subprocess.run([str(Path.home() / '.local/share/uv/tools/modal/bin/modal'), 'app', 'stop', '--yes', app_id], capture_output=True, text=True, timeout=20)
        (folder / 'stop-app.log').write_text(r.stdout + r.stderr)
        try:
            asyncio.run(asyncio.wait_for(billing(folder, app_id), 20))
        except Exception as exc:
            (folder / 'billing-error.txt').write_text(str(exc))
