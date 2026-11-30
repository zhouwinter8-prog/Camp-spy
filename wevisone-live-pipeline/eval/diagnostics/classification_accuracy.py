"""Spatially associated draft category diagnostics, separate coarse and precise."""
import json
import sys
import math
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.diagnostics.evaluate import coarse_match
from eval.diagnostics.two_stage import category_same

def accuracy(data, truth):
    objects = [g for g in truth['objects'] if g.get('level') == 'must' and (not g.get('reflection'))]
    rows = []
    for record in data.get('classifications', []):
        view = record['view']
        candidates = []
        for g in objects:
            f = next((f for f in g['frames'] if abs(f['source_ts'] - record['source_ts']) < 0.26), None)
            if f is None or not coarse_match(view['box'], f['box']):
                continue
            a, b = (view['box'], f['box'])
            distance = abs((a[0] + a[2] - b[0] - b[2]) / 2) / max(30, b[2] - b[0]) + abs((a[1] + a[3] - b[1] - b[3]) / 2) / max(20, b[3] - b[1])
            candidates.append((distance, g))
        if not candidates:
            continue
        _, g = min(candidates, key=lambda x: x[0])
        actual = record['classification'].get('category', '未知')
        rows.append(dict(stage=record['stage'], track_id=record['track_id'], truth_id=g['id'], expected=g['category'], actual=actual, correct=category_same(actual, g['category']), source_ts=record['source_ts']))
    result = {stage: dict(n=sum((r['stage'] == stage for r in rows)), correct=sum((r['correct'] for r in rows if r['stage'] == stage))) for stage in ['coarse', 'precise']}
    for v in result.values():
        v['accuracy'] = v['correct'] / v['n'] if v['n'] else None
    return dict(status='draft', method='closest coarse-position known must at same source time; not manually adjudicated, optional/unmatched excluded', summary=result, rows=rows)
if __name__ == '__main__':
    folder = Path(sys.argv[1])
    data = json.loads((folder / 'evaluation-export.json').read_text())
    truth = json.loads(Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / 'eval/ground_truth.draft.json').read_text())
    r = accuracy(data, truth)
    (folder / 'classification-metrics.json').write_text(json.dumps(r, ensure_ascii=False, indent=2))
    print(r['summary'])
