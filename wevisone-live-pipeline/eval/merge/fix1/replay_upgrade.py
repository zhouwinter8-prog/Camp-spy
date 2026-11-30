"""Actual saved OCR + actual model label: a clearer view must upgrade a candidate."""
import json,sqlite3,tempfile
from pathlib import Path
from assistant.pipeline import Pipeline
from assistant.decision.evidence import apply_coarse
from assistant.understanding.text_classifier import text_key
H=Path(__file__).parent;R=H.parents[2];D=R/'runtime/fix1-guangzhou-final'
rows=json.loads((D/'ocr-cache.json').read_text());db=sqlite3.connect(D/'memory.sqlite')
actual=next(json.loads(r[0]) for r in db.execute("select payload from events where type='coarse_classified'") if '奈雪' in r[0])
with tempfile.TemporaryDirectory() as temp:
 p=Pipeline(Path(temp),300,backend=object());p.agent.add('奶茶店');started=False
 for r in rows:
  if not 24.5<=r['source_ts']<=31:continue
  f=dict(r,frame_path=str(D/'frames'/f"{r['frame_id']:05d}.jpg"));p.observe(f,r['result']['texts'],[])
  if not started:
   items=[i for i in p.fast_pending.values() if '奈雪' in i['text']]
   assert items
   i=items[0];tid=i['track_id'];eid=p.entity_table[tid]['entity_id'];p.classified_texts.setdefault(eid,set()).add(text_key(i['text']))
   apply_coarse(p,[i],dict(coarse_results=[actual['classification']]),0,'realtime');started=True
  p.fast_pending.clear()
 out=dict(actual_model=actual['classification'],alerts=p.alerts,entities=p.memory.rows('select * from entities'),checks=dict(confirmed=any(a['stage']=='confirm' for a in p.alerts),notifications=p.memory.rows('select * from alerts')))
 assert out['checks']['confirmed'] and len(out['checks']['notifications'])==1
 (H/'upgrade-replay.json').write_text(json.dumps(out,ensure_ascii=False,indent=2));print('confirmed with one notification; no GPU calls');p.memory.close()
