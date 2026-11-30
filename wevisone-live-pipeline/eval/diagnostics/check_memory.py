"""Ingest actual cached results, audit query behavior without more inference."""
import datetime
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.memory.store import UnifiedMemory
from assistant.intents.matching import compile_intents
folder = ROOT / 'runtime/refactor/p3-memory'
path = folder / 'memory.sqlite'
if path.exists():
    raise RuntimeError('already ingested')
tracks = json.loads((ROOT / 'runtime/refactor/p1-tracks/evaluation-export.json').read_text())['tracks']
byid = {t['track_id']: t for t in tracks}
results = json.loads((folder / 'results.json').read_text())
m = UnifiedMemory(path, 'cached-dev', '2026-11-07')
for t in tracks:
    for v in t['views']:
        snapshot = dict(t, views=[v], t_last=v['source_ts'], best_view=v)
        m.save_track(snapshot, 1000 + v['source_ts'])
for i, r in enumerate(results):
    m.record_understanding(byid[r['track_id']], r, r['view'], 2000 + i)
m.set_profile('drink_wish', '想喝奶茶', at=999)
for intent in compile_intents('想喝奶茶，找厕所'):
    m.add_intent(intent, '想喝奶茶，找厕所', at=999)
m.create_episode(at=3000)
qa = []
r = m.query('看到什么', as_of=1999)
qa.append(dict(question='理解完成前不得出现核验实体', correct=not r['evidence'], result=r))
r = m.query('会话后看到什么', as_of=3000)
qa.append(dict(question='会话后实体附带时间和截图', correct=bool(r['evidence']) and all((e['screenshot'] for e in r['evidence'])), result=r))
m.close()
m = UnifiedMemory(path, 'next-day', '2026-11-08')
r = m.query('昨天想喝什么', as_of=4000)
qa.append(dict(question='跨天画像', correct='奶茶' in r['answer'], result=r))
r = m.query('昨天看到什么', as_of=4000)
qa.append(dict(question='跨天历史实体', correct=bool(r['evidence']), result=r))
r = m.query('还有什么待办', as_of=4000)
qa.append(dict(question='看到店铺不冒充购买完成', correct='想喝奶茶' in r['answer'], result=r))
export = m.export()
m.close()
(folder / 'memory-export.json').write_text(json.dumps(export, ensure_ascii=False, indent=2))
calls = {json.dumps(r['calls'], sort_keys=True) for r in results}
calls = [json.loads(c) for c in calls]
data = dict(tracks=tracks, entities=export['entities'], alerts=[], gpu_calls=sum((len(c) for c in calls)), gpu_requests=len(calls), gpu_seconds=sum((r['batch_gpu_seconds'] for r in results)), qa=qa, notes=['缓存离线理解，不具有实时HUD延迟；问答检查是存储语义检查，不能代替名称识别准确率', '标签未确认，draft；模型两次回答一致也可能一起错读'])
(folder / 'evaluation-export.json').write_text(json.dumps(data, ensure_ascii=False, indent=2))
print(json.dumps(dict(entities=len(export['entities']), qa=[dict(question=q['question'], correct=q['correct']) for q in qa]), ensure_ascii=False))
