"""Post-session and simulated-next-day queries on a backup of the real database."""
import datetime
import json
import sqlite3
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.memory.store import UnifiedMemory
from assistant.intents.matching import compile_intents
folder = Path(sys.argv[1])
copy_path = folder / 'qa-memory.sqlite'
if copy_path.exists():
    raise RuntimeError('QA already run')
src = sqlite3.connect(folder / 'memory.sqlite')
dst = sqlite3.connect(copy_path)
src.backup(dst)
src.close()
dst.close()
data = json.loads((folder / 'evaluation-export.json').read_text())
truth = json.loads((ROOT / 'eval/ground_truth.draft.json').read_text())
session = folder.name
m = UnifiedMemory(copy_path, session)
day = m.rows('SELECT day FROM sessions WHERE id=?', (session,))[0]['day']
qa = []
rule = compile_intents('奶茶')[0]['rule']
expected = {g['canonical_name'] for g in truth['objects'] if g['category'] == '奶茶店' and g.get('level') == 'must'}

def check(question, rule, expected_names):
    r = m.query(question, rule=rule)
    names = {e['canonical_name'] for e in r['evidence']}
    qa.append(dict(question=question, correct=names == expected_names, result=r, expected=sorted(expected_names), type='visual_recall'))
check('刚才看到过哪些奶茶店', rule, expected)
check('刚才厕所标识在哪里', compile_intents('厕所')[0]['rule'], {'厕所指示牌'})
m.close()
next_day = (datetime.date.fromisoformat(day) + datetime.timedelta(days=1)).isoformat()
m = UnifiedMemory(copy_path, 'qa-next-day', next_day)
m.db.execute("UPDATE sessions SET kind='test-no-video' WHERE id='qa-next-day'")
m.db.commit()
check('昨天看到过哪些奶茶店', rule, expected)
r = m.query('昨天想喝什么')
qa.append(dict(question='昨天想喝什么', correct='奶茶' in r['answer'], result=r, type='profile_history'))
r = m.query('还有什么待办')
qa.append(dict(question='待办不因看到店铺冒充购买完成', correct='奶茶' in r['answer'] and '厕所' in r['answer'], result=r, type='task_state'))
first = m.rows('SELECT MIN(available) AS first FROM entity_versions')[0]['first']
r = m.query('昨天看到什么', as_of=first - 0.001)
qa.append(dict(question='历史时刻不得泄漏后续实体', correct=not r['evidence'], result=r, type='causal_memory'))
m.close()
data['qa'] = qa
data['native_hud'] = True
(folder / 'evaluation-export.json').write_text(json.dumps(data, ensure_ascii=False, indent=2))
(folder / 'qa.json').write_text(json.dumps(qa, ensure_ascii=False, indent=2))
print([(q['question'], q['correct']) for q in qa])
