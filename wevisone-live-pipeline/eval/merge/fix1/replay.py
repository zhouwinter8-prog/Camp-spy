"""Offline replay of saved OCR and actual model responses. Never calls a model."""
import json,tempfile
from pathlib import Path
from assistant.perception.tracking import Tracker
from assistant.intents.realtime_policy import best_reading
from assistant.understanding.qwen import reading
from assistant.pipeline import Pipeline
H=Path(__file__).parent;R=H.parents[2];out={}
for name in ['merge-guangzhou-15','merge-mall']:
 rows=json.loads((R/'runtime'/name/'ocr-cache.json').read_text());t=Tracker()
 with tempfile.TemporaryDirectory() as d:
  p=Pipeline(Path(d),300,backend=object());p.agent.add('厕所标识');scouts=[]
  for row in rows:
   frame=dict(row);frame['frame_path']=str(R/'runtime'/name/'frames'/f"{row['frame_id']:05d}.jpg")
   t.update(frame,row['result']['texts'])
   p.observe(frame,row['result']['texts'],[])
   if p.ground_pending:
    g=p.ground_pending[-1];scouts.append(dict(ts=g['source_ts'],visual_scout=g.get('visual_scout',False),regions=g['board_regions']));p.ground_pending.clear()
  out[name]=dict(tracks=[dict(track_id=x['track_id'],entity_id=x['entity_id'],best=best_reading(x),views=[dict(ts=v['source_ts'],text=v['text'],reflection=v['reflection']) for v in x['views']]) for x in t.export()],icon_candidates=scouts)
  p.memory.close()
old=json.loads((R/'runtime/merge-guangzhou-15/gpu-service.json').read_text());raws=[s for call in old for c in call.get('calls',[]) if c.get('task')=='visual_transcription' for s in c.get('responses',[])]
out['actual_readings']=[dict(raw=r,labels=reading(r)) for r in raws]
tracks=out['merge-guangzhou-15']['tracks'];positive=[t for t in tracks if any(22<=v['ts']<=31 and '奈雪' in v['text'] and not v['reflection'] for v in t['views'])]
out['checks']=dict(positive_naixue_tracks=[t['track_id'] for t in positive],no_yoshinoya_in_naixue=all(not any('YOSHINOYA' in v['text'] or '吉野家' in v['text'] for v in t['views']) for t in positive),malformed_dropped=all(not x['labels'] for x in out['actual_readings'] if x['raw'].startswith('```json') and not x['raw'].rstrip().endswith('```')),mall_visual_candidates=sum(x['visual_scout'] for x in out['merge-mall']['icon_candidates']))
(H/'replay.json').write_text(json.dumps(out,ensure_ascii=False,indent=2));print(json.dumps(out['checks'],ensure_ascii=False));assert positive and out['checks']['no_yoshinoya_in_naixue'] and out['checks']['mall_visual_candidates']
