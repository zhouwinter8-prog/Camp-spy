import sys,json,time,os,signal
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));H=ROOT/'eval/merge';OLD=ROOT.parent/'live-pipeline'
from assistant.cloud.modal_worker import app,Vision
from eval.agent.real import stop_app
m=json.loads((OLD/'eval/model_compare/manifest.json').read_text());w=json.loads((H/'workload.json').read_text());out=[];active={}
def deadline(*_):
 if active.get('app'):stop_app(active['app'],H/'refine')
 raise TimeoutError('refine 240s')
(H/'refine').mkdir(exist_ok=True);(H/'refine/budget.json').write_text(json.dumps(dict(cap_usd=.168,hard_wall_s=240,estimated_runtime_s=[65,140],estimated_cost_usd=[.03,.08],reason='Generic category-label parsing fix and task-relevant precision admission; no A/B retuning.')))
signal.signal(signal.SIGALRM,deadline);signal.alarm(240);os.chdir(ROOT.parent)
try:
 with app.run():
  active['app']=app.app_id;(H/'refine/app.json').write_text(json.dumps(active));e=Vision();e.warmup.remote()
  for c in m['C']:
   t=time.time();r=e.evaluate.remote(dict(text=c['text']));out.append(dict(id=c['id'],section='C',result=r,wall_s=time.time()-t));(H/'refine/C.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
  t=time.time();c=e.evaluate.remote(dict(texts=w['texts']));(H/'refine/workload-classification.json').write_text(json.dumps(dict(result=c,wall_s=time.time()-t),ensure_ascii=False,indent=2))
  diag=[]
  for case in m['A'][:4]:
   data=(OLD/case['crop']['image']).read_bytes();t=time.time();r=e.ground.remote(data,['restroom sign'],[dict(box=[0,0,960,540])]);diag.append(dict(id=case['id'],result=r,wall_s=time.time()-t));(H/'refine/ground.json').write_text(json.dumps(diag,ensure_ascii=False,indent=2))
  # Save genuine final-code C run beside previous raw outputs.
  old=json.loads((H/'offline.json').read_text());(H/'offline-initial.json').write_text(json.dumps(old,ensure_ascii=False,indent=2));(H/'offline.json').write_text(json.dumps([r for r in old if r['section']!='C']+out,ensure_ascii=False,indent=2))
finally:
 signal.alarm(0)
 if active.get('app'):stop_app(active['app'],H/'refine')
