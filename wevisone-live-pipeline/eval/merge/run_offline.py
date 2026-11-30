"""Phase 1, product shared-engine entry points and frozen model_compare manifest."""
import sys,json,time,os,signal,subprocess,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
H=ROOT/'eval/merge';OLD=ROOT.parent/'live-pipeline';M=json.loads((OLD/'eval/model_compare/manifest.json').read_text())
from assistant.cloud.modal_worker import app,Vision,prepare_weights
from eval.agent.real import stop_app
active={}
def timeout(*_):
 if active.get('app'):stop_app(active['app'],H)
 raise TimeoutError('phase1 600s conservative budget stop')
signal.signal(signal.SIGALRM,timeout)
signal.alarm(500)
rows=[]
(H/'phase1-budget.json').write_text(json.dumps(dict(cap_usd=.42,hard_wall_s=600,estimated_runtime_s=[220,400],estimated_cost_usd=[.15,.28],rate_upper_usd_per_s=.0007,stop='600s hard app stop; no automatic rerun'),indent=2))
def call(id,section,job):
 t=time.time();r=engine.evaluate.remote(job);row=dict(id=id,section=section,result=r,wall_s=time.time()-t)
 rows.append(row);(H/'offline.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));print(id,round(row['wall_s'],2),flush=True)
os.chdir(ROOT.parent)
try:
 with app.run():
  active['app']=app.app_id;(H/'phase1-app.json').write_text(json.dumps(active));print(prepare_weights.remote(),flush=True);engine=Vision();print(engine.warmup.remote(),flush=True)
  for c in M['A']:
   for sec,asset in [('A1','full'),('A2','crop')]:
    call(c['id']+'-'+asset,sec,dict(jpeg=(OLD/c[asset]['image']).read_bytes(),prompt=M['prompts'][sec],max_tokens=96 if sec=='A1' else 64))
  for sec in ['B_crop','B_full']:
   for c in M[sec]:call(c['id'],sec,dict(jpeg=(OLD/c['asset']['image']).read_bytes(),prompt=M['prompts'][sec],max_tokens=96 if sec=='B_crop' else 192))
  for c in M['C']:call(c['id'],'C',dict(text=c['text']))
finally:
 signal.alarm(0)
 if active.get('app'):stop_app(active['app'],H)
