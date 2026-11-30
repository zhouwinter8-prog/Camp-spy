"""Re-execute frozen REAL model plans with final local structural-name fix; no model calls."""
import json,hashlib
from pathlib import Path
from eval.merge.focus import run
h=Path(__file__).parent;source=h/'voice/focus.json';original=json.loads(source.read_text());responses=iter(c for row in original for c in row['model_calls'])
def brain(ctx):
    c=next(responses)
    assert c.get('mode')==ctx.get('mode')
    return dict(raw=c['raw'],gpu_seconds=0)
rows=run(brain)
(h/'focus-policy-replay.json').write_text(json.dumps(dict(source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),kind='final local policy replay of real model outputs, no new model inference',results=rows),ensure_ascii=False,indent=2));print([(r['name'],r['pass_effect']) for r in rows])
