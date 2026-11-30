import json,sqlite3,subprocess
from pathlib import Path
from eval.report import compare,markdown,measure,named_metrics
from eval.merge.fix1.check_memory import check
H=Path(__file__).parent;R=H.parents[2];G=R/'runtime/fix1-guangzhou-verified';M=R/'runtime/fix1-mall'
folders=[R.parent/'live-pipeline/runtime/unify-a2/live',R/'runtime/merge-guangzhou-15',G]
c=compare(folders,1.5);(H/'comparison').mkdir(exist_ok=True);(H/'comparison/comparison.json').write_text(json.dumps(c,ensure_ascii=False,indent=2));(H/'comparison/comparison.md').write_text(markdown(c))
checks={p.name:check(p) for p in [G,M]};(H/'memory-checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2))
fg=json.loads((G/'source-freeze.json').read_text());fm=json.loads((M/'source-freeze.json').read_text());freeze=dict(equal=fg==fm,diff=[k for k in fg if fg[k]!=fm.get(k)]);(H/'freeze-equality.json').write_text(json.dumps(freeze,indent=2))
summaries={}
for p in [G,M]:
 x=json.loads((p/'evaluation-export.json').read_text());s=json.loads((p/'final-state.json').read_text());db=sqlite3.connect(p/'memory.sqlite');ev=[(k,json.loads(v)) for k,v in db.execute('select type,payload from events')];db.close()
 acks=[a for a in x['alerts'] if a.get('hud_wall_s') is not None]
 alerts=[]
 for a in acks:alerts.append({k:a.get(k) for k in ['alert_id','intent','stage','canonical_name','category','source_ts','hud_wall_s','hud_source_ts']})
 receipts=[v for k,v in ev if k=='display_ack'];cpu=[v['rpc_s'] for k,v in ev if k=='cpu_scan'];expired=[v for k,v in ev if k=='realtime_expired'];grounds=[v for k,v in ev if k=='grounding'];retracted=[v for k,v in ev if k=='hint_resolved' and v.get('outcome')=='retracted']
 from collections import Counter
 dup=[dict(identity=list(k),count=n) for k,n in Counter((a['intent'],a['hint_key']) for a in x['alerts'] if a.get('stage')=='confirm').items() if n>1]
 summaries[p.name]=dict(scanned=s['scanned'],dropped=s.get('dropped'),failed=s['failed'],gpu_seconds=x['gpu_seconds'],hud_alerts=alerts,display_receipts=receipts,expired=expired,ground_calls=len(grounds),ground_positive_frames=[v['source_ts'] for v in grounds if v['objects']],duplicate_confirmations=dup,retractions=retracted,tasks=s['tasks'],cpu_rpc_s=cpu)
(H/'live-summary.json').write_text(json.dumps(summaries,ensure_ascii=False,indent=2));print(json.dumps({k:{a:b for a,b in v.items() if a not in ['display_receipts','cpu_rpc_s','expired','hud_alerts','retractions']} for k,v in summaries.items()},ensure_ascii=False,indent=2))
