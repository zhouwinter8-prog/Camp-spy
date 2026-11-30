"""Measured single-vote baseline, no new classification experiments."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'runtime/unify-a2'
out.mkdir(parents=True, exist_ok=True)
old = json.load(open(ROOT / 'runtime/board-icon/comparison.json'))['board_icon']['gpu_split_board']
diag = json.load(open(ROOT / 'runtime/icon-split/diagnostic/crop-results.json'))
icons = sum((c['finished_at'] - c['started_at'] for c in diag['calls'] if c['task'] == 'visual_transcription'))
split = dict(precise=old['precise'], icon_questions=icons, blind=0.0, classification=old['classification'])
total = sum(split.values()) * 1.2
r = dict(passes=total < 48, estimated_gpu_seconds=total, measured_workload_gpu_seconds=sum(split.values()), split=split, uncertainty_multiplier=1.2, threshold=48, assumptions=['Reuse previous single-vote measured cost, same models and category definitions. No new classifier experiment.', 'Keep previous precise workload and all5icon candidate slots; blind0; add20percent overhead reserve.'])
(out / 'preflight.json').write_text(json.dumps(r, ensure_ascii=False, indent=2))
print(r)
