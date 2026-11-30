"""Capacity gate from cached workload and the dev-only classifier measurement."""
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.understanding.text_classifier import score_decision
folder = ROOT / 'runtime/unify'
diag = folder / 'diagnostic-retry'
dev = json.load(open(diag / 'dev-raw.json'))
held = json.load(open(diag / 'heldout-raw.json'))
selection = json.load(open(diag / 'threshold-selection.json'))['selected']
cases = json.load(open(ROOT / 'runtime/board-icon/diagnostic-retry/text-evaluation.json'))['cases']
old = json.load(open(ROOT / 'runtime/board-icon/diagnostic-retry/text-evaluation.json'))['result']
old_dev_time = sum((c['gpu_seconds'] for c in old['calls'][:3]))
ratio = dev['gpu_seconds'] / old_dev_time
previous = json.load(open(ROOT / 'runtime/board-icon/comparison.json'))['board_icon']['gpu_split_board']
icon = json.load(open(ROOT / 'runtime/icon-split/diagnostic/crop-results.json'))
icon_time = sum((c['finished_at'] - c['started_at'] for c in icon['calls'] if c['task'] == 'visual_transcription'))
total = previous['precise'] + icon_time + previous['classification'] * ratio
out = dict(passes=total < 48, estimated_gpu_seconds=total, threshold=48, split=dict(precise=previous['precise'], icon_questions=icon_time, blind=0, classification=previous['classification'] * ratio), dev_classifier_gpu_s=dev['gpu_seconds'], dev_single_vote_gpu_s=old_dev_time, classifier_ratio=ratio, selected=selection, assumptions=['No blind scans. Retain previous precise workload and all5saved icon slots.', 'Scale prior text GPU cost by dev-only normalized scoring/single-vote measured ratio; live batches can differ.'])
for name, raw, subset in [('dev', dev, cases[:24]), ('heldout', held, cases[24:])]:
    decisions = [score_decision(r['label_probabilities'], selection['threshold'], selection['margin']) for r in raw['results']]
    out[name] = dict(correct=sum((d['category'] == c['expected'] for d, c in zip(decisions, subset))), n=len(subset), uncertain=sum((d['category'] == '未知' for d in decisions)), gpu_seconds=raw['gpu_seconds'], decisions=decisions)
(folder / 'preflight.json').write_text(json.dumps(out, ensure_ascii=False, indent=2))
print(json.dumps(out, ensure_ascii=False, indent=2))
