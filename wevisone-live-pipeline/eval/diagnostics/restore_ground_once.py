"""Bounded original-frame ground+verify gate; no whole-pipeline execution."""
import asyncio,json,os,signal,subprocess,time
from pathlib import Path
from assistant.config import ROOT
from assistant.cloud.budget import budget,billing
base=ROOT/'runtime/restore-ground';previous=list(base.glob('offline-startup-*/started.json'))
if len(previous)>=3:raise RuntimeError('Initial start plus two startup retries exhausted')
if list(base.glob('offline-startup-*/results.json')):raise RuntimeError('Answered offline evaluation already exists')
folder=base/f'offline-startup-{len(previous)+1}'
truth=json.loads((ROOT/'eval/truth/restore_ground.draft.json').read_text())
budget(folder,'original-frame board-triggered ground+crop verification',[65,230],['single A10G; no CPU service calls','one answered evaluation; stop250s','no full pipeline replay'],cost=[.02,.12],estimated_gpu_s=55,frames=len(truth['samples']))
(folder/'started.json').write_text(json.dumps(dict(at=time.time())))
cli=str(Path.home()/'.local/share/uv/tools/modal/bin/modal')
signal.signal(signal.SIGALRM,lambda *_:(_ for _ in ()).throw(TimeoutError('250s offline diagnostic wall')));signal.alarm(250)
os.chdir(ROOT.parent)
from assistant.cloud.modal_worker import app,Vision
app_id=None
try:
 with app.run():
  app_id=app.app_id;(folder/'modal-app.json').write_text(json.dumps(dict(app_id=app_id,started_at=time.time())))
  model=Vision();ready=model.warmup.remote();(folder/'startup.json').write_text(json.dumps(ready));responses=[]
  for sample in truth['samples']:
   result=model.ground.remote(Path(sample['original_path']).read_bytes(),sample['queries'])
   responses.append(dict(sample,result=result));(folder/'results.json').write_text(json.dumps(responses,ensure_ascii=False,indent=2))
finally:
 signal.alarm(0);(folder/'finished.json').write_text(json.dumps(dict(at=time.time(),app_id=app_id)))
 if app_id:
  r=subprocess.run([cli,'app','stop','--yes',app_id],capture_output=True,text=True,timeout=20);(folder/'stop-app.log').write_text(r.stdout+r.stderr)
  try:asyncio.run(asyncio.wait_for(billing(folder,app_id),20))
  except Exception as exc:(folder/'billing-error.txt').write_text(str(exc))
