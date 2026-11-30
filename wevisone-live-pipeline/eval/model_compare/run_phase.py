"""Sequential bounded phases, app-scoped cost receipts, persistent raw answers."""
import argparse,asyncio,hashlib,json,os,signal,subprocess,threading,time
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
from assistant.cloud.budget import billing
from eval.model_compare.jobs import make_jobs
p=argparse.ArgumentParser();p.add_argument('--phase',choices=['base','base-retry','vl','vl-retry'],required=True);a=p.parse_args()
phase=a.phase;os.environ['COMPARE_PHASE']='base' if phase.startswith('base') else 'vl'
raw=HERE/'raw';raw.mkdir(exist_ok=True);folder=raw/phase;folder.mkdir(exist_ok=True)
if (folder/'started.json').exists():raise RuntimeError('This measured phase already started; do not silently rerun')
if phase.startswith('vl'):
 previous=json.loads((raw/'base-retry'/'confirmed-stop.json').read_text())
 if previous['state']!='stopped' or str(previous['tasks'])!='0':raise RuntimeError('Previous app must be stopped with zero tasks before next GPU phase')
limit=HERE/'BUDGET.json'
if not limit.exists():
 limit.write_text(json.dumps(dict(started_at=time.time(),estimated_gpu_seconds=[600,1100],estimated_compute_usd=[.30,.60],storage_and_build_reserve_usd=.20,estimated_total_usd=[.50,.80],metering_cap_usd=1.,hard_wall_s=1500,conservative_all_resource_rate_per_s=.0005,compute_stop_usd=.80,models_on_local_disk=False,resources='one A10G; max1/min0; sequential apps; scaledown10s',stop_conditions=['global1500s watchdog','app charges>=0.80 leaves storage reserve','inference failure stops this phase','no second phase until stopped/0 tasks'],new_paid_options=False),indent=2))
budget=json.loads(limit.read_text());deadline=budget['started_at']+budget['hard_wall_s']
if time.time()>=deadline:raise RuntimeError('Global task runtime budget exhausted')
spent=sum(json.loads(p.read_text()).get('app_cost_usd',0) for p in raw.glob('*/billing.json'))
if spent>=.80:raise RuntimeError('Compute cost reserve reached')
(folder/'started.json').write_text(json.dumps(dict(at=time.time(),phase=phase,budget_remaining_compute=.80-spent,manifest_sha256=hashlib.sha256((HERE/'manifest.json').read_bytes()).hexdigest())))
cli=str(Path.home()/'.local/share/uv/tools/modal/bin/modal');app_id=None;finished=threading.Event()
def stop():
 file=folder/'modal-app.json'
 if file.exists():
  aid=json.loads(file.read_text())['app_id'];r=subprocess.run([cli,'app','stop','--yes',aid],capture_output=True,text=True,timeout=20);(folder/'stop-app.log').write_text(r.stdout+r.stderr);return aid
def watch():
 if not finished.wait(max(0,deadline-time.time())):
  try:stop()
  except Exception as e:(folder/'watchdog-error.txt').write_text(str(e))
threading.Thread(target=watch,daemon=True).start()
signal.signal(signal.SIGALRM,lambda *_:(_ for _ in ()).throw(TimeoutError('Global1500s budget')));signal.alarm(max(1,int(deadline-time.time())))
os.chdir(ROOT.parent)
from eval.model_compare.worker import app,Runner,weights
models=['wevisone','lm'] if phase.startswith('base') else ['vl']
revision=json.loads((HERE/'model-revisions.json').read_text())['Qwen/Qwen3-VL-4B-Instruct']
revs=dict(wevisone='6b44a45873b4bbc7dca383922504430dc60eca23',lm='cdbee75f17c01a7cc42f958dc650907174af0554',vl=revision)
try:
 with app.run():
  app_id=app.app_id;(folder/'modal-app.json').write_text(json.dumps(dict(app_id=app_id,volume_id=weights.object_id,at=time.time())))
  runner=Runner();metadata=[]
  for model in models:
   if time.time()>deadline-30:raise TimeoutError('Insufficient runtime budget')
   info=runner.load.remote(model,revs[model]);metadata.append(info);(folder/'load.json').write_text(json.dumps(metadata,indent=2));print('LOADED',model,info['cold_load_s'],flush=True)
   jobs=make_jobs(model)
   with (folder/(model+'.jsonl')).open('w') as output:
    for index,job in enumerate(jobs):
     if time.time()>deadline-25:raise TimeoutError('Budget runtime stop before next call')
     result=runner.infer.remote(job);output.write(json.dumps(result,ensure_ascii=False)+'\n');output.flush()
     if index%10==0:print('PROGRESS',model,index+1,'/',len(jobs),flush=True)
   (folder/(model+'-unloaded.json')).write_text(json.dumps(runner.close.remote()))
  (folder/'complete.json').write_text(json.dumps(dict(at=time.time(),models=models)))
finally:
 signal.alarm(0)
 try:
  stop()
  for _ in range(12):
   response=subprocess.run([cli,'app','list','--json'],capture_output=True,text=True,timeout=15)
   rows=[r for r in json.loads(response.stdout) if r['app_id']==app_id]
   if rows and rows[0]['state']=='stopped' and str(rows[0]['tasks'])=='0':
    (folder/'confirmed-stop.json').write_text(json.dumps(rows[0],indent=2));break
   time.sleep(2)
  if app_id:
   try:asyncio.run(asyncio.wait_for(billing(folder,app_id),25))
   except Exception as e:(folder/'billing-error.txt').write_text(str(e))
 finally:
  finished.set();(folder/'finished.json').write_text(json.dumps(dict(at=time.time(),app_id=app_id)))
