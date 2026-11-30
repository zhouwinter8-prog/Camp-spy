"""One answered evaluation; up to two authorized startup-only retries."""
import asyncio,json,os,signal,subprocess,time,shutil
from pathlib import Path
from assistant.config import ROOT,CONFIG
from assistant.cloud.budget import budget,billing
from eval.diagnostics.tile_tools.tiles import board_tiles
base=ROOT/'runtime/tile-verify-fix'
previous=list(base.glob('startup-*/started.json'))
if len(previous)>=2:raise RuntimeError('Two additional starts exhausted')
if list(base.glob('startup-*/results.json')) or (ROOT/'runtime/tile-verify/diagnostic/results.json').exists():raise RuntimeError('An answered offline evaluation already exists')
folder=base/f'startup-{len(previous)+1}'
truth=json.loads((ROOT/'eval/truth/tile_verify.draft.json').read_text());jobs=[]
for case in truth['cases']:
 assert Path(case['view']['original_path']).is_file()
 tiles=board_tiles(case['view'])
 assert len(tiles)==len(case['tiles'])
 for tile,annotated in zip(tiles,case['tiles']):
  assert tile['box']==annotated['box']
  for category in annotated['draft_labels']:
   jobs.append(dict(case_id=case['id'],tile_index=tile['index'],category=category,jpeg=tile['jpeg']))
budget(folder,'original-frame board_tiles offline gate',[65,230],['single A10G; no extra models/containers','warmup must pass before questions','hard stop250s; one answered evaluation only'],cost=[.02,.10],estimated_gpu_s=35,examples=len(jobs),disk_free_bytes=shutil.disk_usage(ROOT).free)
(folder/'started.json').write_text(json.dumps(dict(at=time.time())))
signal.signal(signal.SIGALRM,lambda *_:(_ for _ in ()).throw(TimeoutError('250s diagnostic wall')));signal.alarm(250)
os.chdir(ROOT.parent)
from assistant.cloud.modal_worker import app,Vision
app_id=None
cli=str(ROOT.home()/'.local/share/uv/tools/modal/bin/modal')
try:
 with app.run():
  app_id=app.app_id;(folder/'modal-app.json').write_text(json.dumps(dict(app_id=app_id,started_at=time.time())))
  model=Vision();ready=model.warmup.remote()
  (folder/'startup.json').write_text(json.dumps(dict(config_import=True,model_loaded=True,warmup=ready)))
  responses=[]
  for start in range(0,len(jobs),CONFIG['tiles']['batch_size']):
   result=model.tile_batch.remote(jobs[start:start+CONFIG['tiles']['batch_size']]);responses.append(result)
   (folder/'results.json').write_text(json.dumps(responses,ensure_ascii=False,indent=2))
finally:
 signal.alarm(0);(folder/'finished.json').write_text(json.dumps(dict(at=time.time(),app_id=app_id)))
 if app_id:
  r=subprocess.run([cli,'app','stop','--yes',app_id],capture_output=True,text=True,timeout=20);(folder/'stop-app.log').write_text(r.stdout+r.stderr)
  r=subprocess.run([cli,'app','list','--json'],capture_output=True,text=True,timeout=20);(folder/'apps-after-stop.json').write_text(r.stdout)
  try:asyncio.run(asyncio.wait_for(billing(folder,app_id),20))
  except Exception as exc:(folder/'billing-error.txt').write_text(str(exc))
