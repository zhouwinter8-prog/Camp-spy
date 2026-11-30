"""Offline gate only: cached artifacts and measured GPU timings, no inference."""
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
folder = ROOT / 'runtime/icon-split'
diag = folder / 'diagnostic'
r = json.load(open(diag / 'crop-results.json'))
manifest = json.load(open(folder / 'offline/manifest.json'))
e = json.load(open(diag / 'text-evaluation.json'))
previous = json.load(open(ROOT / 'runtime/board-icon/comparison.json'))['board_icon']
oldtext = json.load(open(ROOT / 'runtime/board-icon/diagnostic-retry/text-evaluation.json'))
positives = {'t00018', 't00024', 't00027'}
detected = {x['track_id'].rsplit('-', 1)[0] for x in r['results'] if x['entity']['category'] == '厕所标识' and x['entity']['confirmable']}
ratio = e['result']['gpu_seconds'] / oldtext['result']['gpu_seconds']
split = previous['gpu_split_board']
vision = sum((c['finished_at'] - c['started_at'] for c in r['calls'] if c['task'] == 'visual_transcription'))
estimate = split['precise'] + split['blind'] + split['classification'] * ratio + vision
out = dict(truth='draft', positive_boards_detected=len(positives & detected), positive_boards=3, control_false_positives=list(detected - positives), controls_with_no_candidates=[m['track_id'] for m in manifest if m['track_id'] not in positives and (not m['candidates'])], recognition_pass=len(positives & detected) >= 2 and (not detected - positives), gpu_estimate=dict(precise=split['precise'], blind=split['blind'], classification=split['classification'] * ratio, icon_questions=vision, total=estimate, threshold=48, text_cost_ratio=ratio, assumptions=['Retain previous precise and blind workload; remove whole-board question allocation.', 'Charge all five saved candidate slots at measured batch duration; scale previous classification by measured 31-string two-vote/single-vote cost ratio.', 'No credit for speculative early intent completion or avoided future scans; batch-size and dependent-round overhead may increase cost.']), capacity_pass=estimate < 48)
for name, a, b in [('dev', 0, 24), ('heldout', 24, 31)]:
    pairs = list(zip(e['cases'][a:b], e['result']['results'][a:b]))
    out[name] = dict(correct=sum((x['expected'] == y['category'] for x, y in pairs)), n=b - a, uncertain=sum((y['category'] == '未知' for x, y in pairs)))
out['passes'] = out['recognition_pass'] and out['capacity_pass']
out['live_run'] = 'not started: GPU capacity gate failed' if not out['passes'] else 'authorized once'
(folder / 'gate.json').write_text(json.dumps(out, ensure_ascii=False, indent=2))
print(json.dumps(out, ensure_ascii=False, indent=2))
