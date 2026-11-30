"""Bounded real shared-model/CPU measurements after offline regression passes."""
import json,time,signal,subprocess,asyncio,io
from pathlib import Path
from PIL import Image
from assistant.cloud.modal_worker import app,Vision,Screen
from assistant.cloud.budget import billing
from assistant.pipeline import Pipeline
from assistant.understanding.text_classifier import text_key
from assistant.perception.tracking import text_similarity
import tempfile
H=Path(__file__).parent;R=H.parents[2];MODAL=str(Path.home()/'.local/share/uv/tools/modal/bin/modal')
(H/'budget.json').write_text(json.dumps(dict(cap_usd=1,diagnostic_wall_limit_s=240,total_stop_s=1000,rate_upper_usd_per_s=.0007,planned_runtime_s=[70,180],planned_diagnostic_cost_usd=[.05,.126],reserved_live_cost_usd=.4,stop='240 second diagnostic watchdog, no automatic retries; two live passes at most, app stop after every phase'),indent=2))
active={};out=dict(classification=None,reads=[],grounds=[],cpu=[])
def save(): (H/'measure.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
def stop(*_):
 if active:subprocess.run([MODAL,'app','stop','--yes',active['app_id']],timeout=20,capture_output=True)
 if _:raise TimeoutError('diagnostic wall stop')
signal.signal(signal.SIGALRM,stop);signal.alarm(240)
# Replay admission first, then measure every unique admitted text in real batches.
rows=json.loads((R/'runtime/merge-guangzhou-15/ocr-cache.json').read_text())
with tempfile.TemporaryDirectory() as d:
 p=Pipeline(Path(d),300,backend=object());p.memory.add_intent(dict(kind='按名称查找',rule=dict(categories=[],canonical_contains='吉野家'),queries=[]),'吉野家');p.agent.add('奶茶店');p.agent.add('厕所标识');texts=set();precise=set();ground=[]
 for row in rows:
  f=dict(row,frame_path=str(R/'runtime/merge-guangzhou-15/frames'/f"{row['frame_id']:05d}.jpg"));p.observe(f,row['result']['texts'],[])
  for tid,item in p.fast_pending.items():
   eid=p.entity_table[tid].get('entity_id',tid)
   if not any(text_similarity(item['text'],old)>=.55 for old in p.classified_texts.get(eid,set())):
    texts.add(text_key(item['text']));p.classified_texts.setdefault(eid,set()).add(text_key(item['text']))
  p.fast_pending.clear();precise.update(p.scheduler.pending)
  if p.ground_pending:ground.append(dict(ts=f['source_ts'],scout=p.ground_pending[-1].get('visual_scout',False),regions=len(p.ground_pending[-1]['board_regions'])))
  p.ground_pending.clear()
 out['workload']=dict(texts=sorted(texts),precise_tracks=len(precise),grounds=ground,source='runtime/merge-guangzhou-15/ocr-cache.json',note='Saved run dropped 24/80 frames; preflight must add missing-frame margin, not assume complete coverage.')
 p.memory.close();save()
try:
 with app.run():
  active['app_id']=app.app_id;(H/'measure-app.json').write_text(json.dumps(active));e=Vision();c=Screen();e.warmup.remote();c.warmup.remote()
  t=time.time();out['classification']=e.classify.remote(sorted(texts));out['classification_wall_s']=time.time()-t;save()
  for ts in [7,24.5,26,29]:
   f=min(rows,key=lambda r:abs(r['source_ts']-ts));im=Image.open(R/'runtime/merge-guangzhou-15/frames'/f"{f['frame_id']:05d}.jpg")
   # Saved full tracking images are only used for frozen boxes; decode source at 1920.
   raw=subprocess.check_output(['ffmpeg','-v','error','-ss',str(f['source_ts']),'-i',str(R.parent/'p0-context/context-20261106-224827/input/guangzhou-context.mp4'),'-frames:v','1','-f','image2pipe','-vcodec','mjpeg','-threads','1','-'])
   native=Image.open(io.BytesIO(raw));det=max(f['result']['texts'],key=lambda v:v['confidence'] if '奈雪' in v['text'] else -1) if ts in [24.5,26] else max(f['result']['texts'],key=lambda v:len(v['text']))
   b=[v*2 for v in det['box']];buf=io.BytesIO();native.crop(b).save(buf,'JPEG');r=e.gpu_batch.remote([dict(track_id=str(ts),jpeg=buf.getvalue())],[]);out['reads'].append(dict(ts=ts,ocr=det,result=r));save()
  mall=R.parent/'videos-cn/01_mall_restroom_icons.mp4'
  for ts in [0,3,6]:
   raw=subprocess.check_output(['ffmpeg','-v','error','-ss',str(ts),'-i',str(mall),'-frames:v','1','-f','image2pipe','-vcodec','mjpeg','-threads','1','-']);r=e.ground.remote(raw,['restroom sign']);out['grounds'].append(dict(ts=ts,result=r));save()
  jpegs=[]
  for ts in [7,12,24,26,29,32]:
   raw=subprocess.check_output(['ffmpeg','-v','error','-ss',str(ts),'-i',str(R.parent/'p0-context/context-20261106-224827/input/guangzhou-context.mp4'),'-frames:v','1','-f','image2pipe','-vcodec','mjpeg','-threads','1','-']);jpegs.append(raw)
  for offset in range(0,len(jpegs),2):
   t=time.time();r=c.scan_many.remote(jpegs[offset:offset+2]);out['cpu'].append(dict(wall_s=time.time()-t,results=r));save()
finally:
 signal.alarm(0);stop()
 if active:asyncio.run(billing(H,active['app_id'],'measure-billing.json'))
