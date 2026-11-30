"""Read-only comparison, draft truth; no model calls."""
import sys
import json
import sqlite3
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.report_slow15_fix import measure
folder = ROOT / 'runtime/board-icon'
live = folder / 'live'
old = measure(ROOT / 'runtime/slow15-fix/repaired', 1.5)
new = measure(live, 1.5)
split = dict(precise=0.0, board_icon_question=0.0, blind=0.0, classification=0.0)
for batch in json.load(open(live / 'gpu-service.json')):
    if 'objects' in batch:
        split['blind'] += batch['gpu_seconds']
        continue
    for c in batch.get('calls', []):
        if c['task'] == 'text_classification':
            split['classification'] += c['gpu_seconds']
        else:
            split['precise'] += c.get('precise_gpu_seconds', c.get('finished_at', 0) - c.get('started_at', 0))
            split['board_icon_question'] += c.get('icon_question_gpu_seconds', 0)
new['gpu_split_board'] = split
text = json.load(open(folder / 'diagnostic-retry/text-evaluation.json'))
scores = [a['expected'] == b['category'] for a, b in zip(text['cases'], text['result']['results'])]
result = dict(truth='draft', repaired=old, board_icon=new, text_accuracy=dict(dev=sum(scores[:24]), dev_n=24, heldout=sum(scores[24:]), heldout_n=7), allocation='Precise / board icon share one batch; duration split by image slots, not separately timed.')
(folder / 'comparison.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
print(json.dumps(result, ensure_ascii=False, indent=2))
