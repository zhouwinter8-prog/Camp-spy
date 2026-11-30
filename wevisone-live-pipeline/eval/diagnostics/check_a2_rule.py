"""Replay category-word admission on saved confirmations; never call models."""
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.understanding.text_classifier import confirmation_supported
out = ROOT / 'runtime/unify-a2'
rows = []
for file in (ROOT / 'runtime').rglob('evaluation-export.json'):
    if any((x in str(file) for x in ('phase-a-source', 'unify-a2'))):
        continue
    try:
        data = json.loads(file.read_text())
    except (ValueError, OSError):
        continue
    for a in data.get('alerts', []):
        if a.get('stage', 'confirm') != 'confirm':
            continue
        name = a.get('canonical_name', '')
        category = a.get('category', '未知')
        rows.append(dict(run=str(file.parent.relative_to(ROOT)), text=name, category=category, category_word_support=confirmation_supported(name, category), name_task_exempt='吉野家' in name, note='This evaluation-only name marks the requested named target; production uses intent canonical_contains, no brand list.'))
cases = [('拾椒', '奶茶店'), ('现炒更好吃', '奶茶店'), ('拾椒 SHIJIAO 川小馆', '奶茶店'), ('奈雪的茶', '奶茶店'), ('公共厕所标识', '厕所标识')]
(out / 'category-rule-replay.json').write_text(json.dumps(dict(actual_confirmation_records=rows, requested_cases=[dict(text=t, category=c, supported=confirmation_supported(t, c)) for t, c in cases]), ensure_ascii=False, indent=2))
print('records', len(rows), [(t, confirmation_supported(t, c)) for t, c in cases])
