"""Live all-frame perception -> first-readable track jobs -> causal memory -> HUD."""
import base64,copy,datetime,io,json,queue,threading,time
from pathlib import Path
from PIL import Image
from tracking import Tracker,arrival_statistics,text_similarity
from scheduling import TrackScheduler,deadline_key,departure_source
from two_stage import TwoStage
from text_classifier import text_key
from unified_memory import UnifiedMemory
from intents import compile_intents,entity_matches,coarse_relevance,perception_queries
from benchmark_batch import crop_job
from hud_state import overlay_state
from realtime_policy import IconBudget,changed,best_reading
from board_icon import BoardPolicy,board_candidate,icon_categories

class FrameBuffer:
 def __init__(self):self.q=queue.Queue();self.closed=False;self.dropped=0
 def put(self,frame):
  if self.closed:return False
  self.q.put(frame);return True
 def take(self,timeout=.1):
  try:return self.q.get(timeout=timeout)
  except queue.Empty:return None
 def close(self):self.closed=True
 def pending_count(self):return self.q.qsize()

class Pipeline:
 def __init__(self,folder,seconds=300,backend=None,backend_factory=None):
  self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True);(self.folder/'frames').mkdir(exist_ok=True);(self.folder/'crops').mkdir(exist_ok=True);(self.folder/'originals').mkdir(exist_ok=True)
  self.memory=UnifiedMemory(self.folder/'memory.sqlite',self.folder.name)
  self.lock=threading.RLock();self.mailbox=FrameBuffer();self.backend=backend;self.backend_factory=backend_factory
  self.tracker=Tracker(event=self.memory.event)
  self.scheduler=TrackScheduler(event=self.memory.event,estimate={1:1.31,2:1.55,3:1.65,4:1.67})
  self.active=True;self.scanner_done=False;self.frame_id=0;self.preview=b'';self.feed_epoch=None;self.latest=None
  self.fast_runs=0;self.fast_pending={};self.precise_results={};self.classifications=[];self.classified_texts={};self.hints=TwoStage(self.memory.event,self.emit_alert)
  self.blind_icons=False
  self.board_policy=BoardPolicy(self.tracker.max_gap);self.track_categories={};self.ground_pending=[];self.icon_budget=IconBudget();self.scene_previous=None;self.memory_pending={};self.expired_keys=set();self.playback_scale=1.5;self.last_ground=-1e6;self.calls=[];self.alerts=[];self.qa=[];self.ocr_cache=[];self.ground_cache=[]
  self.state=dict(status='waiting',description='等待视频输入',latest_frame=0,processed=0,failed=0,alert=None,reply='',result=None,backend='Modal / WeVisOne-VL 4B BF16 / A10G',backend_ready=False,started=time.time(),deadline=time.time()+seconds,scanned=0)
 def submit(self,jpeg,source_ts):
  if not self.active or time.time()>=self.state['deadline']:raise ValueError('session stopped')
  if not isinstance(source_ts,(int,float)) or not 0<=source_ts<864000:raise ValueError('invalid timestamp')
  im=Image.open(io.BytesIO(jpeg))
  if im.width*im.height>4096*4096:raise ValueError('image too large')
  im=im.convert('RGB');original=im.copy();im.thumbnail((960,540));padded=Image.new('RGB',(960,540));padded.paste(im,((960-im.width)//2,(540-im.height)//2));data=io.BytesIO();padded.save(data,'JPEG',quality=88)
  preview=padded.copy();preview.thumbnail((640,360));png=io.BytesIO();preview.save(png,'PNG')
  with self.lock:
   self.frame_id+=1;now=time.time()
   if self.feed_epoch is None:self.feed_epoch=now-source_ts*self.playback_scale
   frame=dict(frame_id=self.frame_id,source_ts=float(source_ts),received=now,frame_path=str(self.folder/'frames'/f'{self.frame_id:05d}.jpg'),jpeg=data.getvalue())
   # Preserve the same field of view at full resolution for tiny signs/crops.
   original.thumbnail((1920,1080));full=Image.new('RGB',(1920,1080));full.paste(original,((1920-original.width)//2,(1080-original.height)//2))
   original_path=self.folder/'originals'/f'{self.frame_id:05d}.jpg';full.save(original_path,'JPEG',quality=94)
   frame.update(original_path=str(original_path),original_size=full.size)
   Path(frame['frame_path']).write_bytes(frame['jpeg']);self.latest=frame;self.preview=png.getvalue();self.state.update(latest_frame=self.frame_id,source_ts=source_ts,last_received=now)
   self.memory.event('frame_received',{k:v for k,v in frame.items() if k!='jpeg'})
   thumbnail=padded.convert('L').resize((64,36))
   visual_change=changed(self.scene_previous,thumbnail,self.icon_budget.config.change_threshold);self.scene_previous=thumbnail
   if visual_change:self._queue_ground(frame,now,'adjacent frame changed')
  if not self.mailbox.put(frame):raise ValueError('input closed')
  return frame['frame_id']
 def work(self):
  try:
   if self.backend is None:self.backend=self.backend_factory(self.folder)
   self.state.update(backend_ready=True,backend_ready_at=time.time(),status='watching');self.memory.event('backend_ready',self.state.copy())
   verifier=threading.Thread(target=self.verify,daemon=True);verifier.start()
   while self.active and time.time()<self.state['deadline']:
    frame=self.mailbox.take()
    if frame is None:
     if self.mailbox.closed:break
     continue
    group=[frame]
    while len(group)<2 and self.mailbox.pending_count():group.append(self.mailbox.take())
    # Fixed stride only under measurable overload; every input is still persisted.
    if self.mailbox.pending_count()>4:
     keep=[]
     for f in group:
      if f['frame_id']%2:keep.append(f)
      else:self.mailbox.dropped+=1;self.memory.event('perception_downsample',dict(frame_id=f['frame_id'],stride=2,reason='CPU backlog >4'))
     group=keep
    if not group:continue
    with self.lock:
     seeds=[]
     for t in self.tracker.export():
      if t['kind']=='object' and 0<=group[-1]['source_ts']-t['t_last']<=self.tracker.max_gap:
       v=t['views'][-1];seeds.append(dict(track_id=t['track_id'],query=t.get('query'),source_ts=v['source_ts'],box=v['box'],jpeg=Path(v['frame_path']).read_bytes()))
    started=time.time();results=self.backend.scan_many([f['jpeg'] for f in group],seeds=seeds)
    for f,result in zip(group,results):
     saved={k:v for k,v in f.items() if k!='jpeg'};self.ocr_cache.append(dict(saved,result=result))
     self.memory.event('cpu_scan',dict(saved,result=result,rpc_s=(time.time()-started)/len(group)))
     with self.lock:
      self.observe(f,result['texts'],result.get('objects',[]));self.state['scanned']+=1
   self.scanner_done=True
   verifier.join(timeout=max(1,self.state['deadline']-time.time()))
   self.tracker.finish()
   for track in self.tracker.export():self.memory.save_track(track)
   self.hints.expire(final=True);self.memory.create_episode()
  except Exception as exc:
   self.state.update(status='error',error=str(exc) or type(exc).__name__);self.memory.event('pipeline_error',dict(error=str(exc)))
  finally:
   self.scanner_done=True
   if self.backend:self.backend.close()
   self.active=False;self.mailbox.close()
   if self.state['status']!='error':self.state['status']='stopped'
   self.memory.event('session_stop',self.snapshot());self.export()
 def emit_alert(self,payload):
  self.alerts.append(payload);self.memory.event('two_stage_alert',payload)
  self.state['alert']=next((a for a in self.alerts if 'hud_source_ts' not in a),payload)
 def has_board_candidates(self,source_ts=None):
  source_ts=self.state.get('source_ts',0) if source_ts is None else source_ts
  return any(0<=source_ts-t['t_last']<=self.tracker.max_gap and board_candidate(t,self.track_categories.get(t.get('entity_id',t['track_id']))) for t in self.tracker.tracks.values())
 def _queue_ground(self,frame,now,reason):
  if not self.blind_icons:return
  if not perception_queries(self.memory.pending()) or self.has_board_candidates(frame['source_ts']) or frame['source_ts']-self.last_ground<self.tracker.max_gap:return
  self.ground_pending.append(dict(frame,queued_at=now));self.last_ground=frame['source_ts']
  self.ground_pending.sort(key=lambda f:f['source_ts'])
  while len(self.ground_pending)>self.icon_budget.config.max_candidates:
   old=self.ground_pending.pop(0);self.memory.event('icon_superseded',dict(source_ts=old['source_ts'],reason='bounded latest candidates'))
  self.memory.event('icon_trigger',dict(source_ts=frame['source_ts'],reason=reason))
 def observe(self,frame,texts=(),objects=()):
  from intents import TAXONOMY
  words=[w.lower() for i in self.memory.pending() for c in (json.loads(i['rule']).get('categories',[])) for w in TAXONOMY.get(c,{}).get('descriptors',[]) if TAXONOMY.get(c,{}).get('queries')]
  if any(w in row.get('text','').lower() for w in words for row in texts):self._queue_ground(frame,time.time(),'related OCR clue')
  for _,track,payload in self.tracker.update(frame,texts,objects):
   if payload.get('view') and icon_categories(self.memory.pending()):
    bv,bid,_=self.board_policy.prepare(track,track['views'][-1],self.tracker.tracks,self.track_categories.get(track.get('entity_id',track['track_id'])))
    if bid:
     track['board_id']=bid;track['views'][-1]['board_box']=bv['box']
   self.memory.save_track(track)
   eid=track.get('entity_id',track['track_id']);reading=best_reading(track);track['best_text']=reading
   shared=self.precise_results.get(eid)
   if shared and shared.get('status')=='verified' and len(self.hints.entity_evidence.get(eid,set()))<=1:
    self.precise_results[track['track_id']]=shared
   else:self.scheduler.offer(track,time.time(),max(.3,coarse_relevance(track,self.memory.pending())))
   if payload.get('view') and track['first_readable'] is not None:
    view=track['views'][-1];text=reading.get('text') or view.get('text','')
    if view['confidence']>=.55 and len(text_key(text))>=2 and not view.get('reflection') and not any(text_similarity(text,old)>=.55 for old in self.classified_texts.get(track.get('entity_id',track['track_id']),set())):
     self.fast_pending[track['track_id']]=dict(track_id=track['track_id'],text=text,source_ts=view['source_ts'],view=copy.deepcopy(view),enqueued_at=time.time())
 def select_work(self,now):
  self.hints.expire(now);self.scheduler.refill(now);epoch=self.feed_epoch or now
  self.scheduler.feed_epoch=epoch;self.scheduler.playback_scale=self.playback_scale
  candidates=[]
  for kind,pending in [('precise',self.scheduler.pending),('coarse',self.fast_pending)]:
   for tid,item in list(pending.items()):
    track=self.tracker.tracks[tid];eid=track.get('entity_id',tid)
    if kind=='coarse' and any(text_similarity(item['text'],old)>=.55 for old in self.classified_texts.get(eid,set())):
     pending.pop(tid);continue
    key=deadline_key(track,epoch,self.playback_scale,item['enqueued_at'],1.)
    if key[1]<=now:
     self.memory_pending[(kind,tid)]=pending.pop(tid)
     expired=(kind,tid)
     if expired not in self.expired_keys:
      self.expired_keys.add(expired);self.memory.event('realtime_expired',dict(kind=kind,track_id=tid,deadline=key[1],at=now,retained_in_memory=True))
    else:
     self.memory_pending.pop((kind,tid),None);candidates.append((key,kind,tid))
  for g in list(self.ground_pending):
   deadline=epoch+(g['source_ts']+self.tracker.max_gap)*self.playback_scale
   if deadline<=now:
    self.ground_pending.remove(g);self.memory.event('realtime_expired',dict(kind='ground',source_ts=g['source_ts'],deadline=deadline,at=now,retained_in_memory=True))
    self.memory_pending[('ground','latest')]=g
  # Icons use latest eligible view and never claim the earliest deadline of old frames.
  if self.has_board_candidates() or not icon_categories(self.memory.pending()):
   if self.ground_pending:self.memory.event('blind_scan_suppressed',dict(count=len(self.ground_pending),reason='board candidate or no pending icon intent'))
   self.ground_pending.clear()
  if self.ground_pending and self.icon_budget.available(now):
   g=max(self.ground_pending,key=lambda f:f['source_ts']);deadline=epoch+(g['source_ts']+self.tracker.max_gap)*self.playback_scale
   candidates.append(((False,deadline,g['queued_at']),'ground',g['frame_id']))
  channel='realtime'
  if not candidates and self.memory_pending:
   # Only use genuinely idle GPU, within the unused observed input budget.
   duration=(self.state.get('source_ts',0)+.5)*self.playback_scale
   remaining=duration*.8-sum(r.get('gpu_seconds',0.) for r in self.calls)
   if remaining>=max(self.scheduler.estimate.values()):
    channel='memory'
    for (kind,tid),item in list(self.memory_pending.items()):
     if kind=='ground':continue # retained frame evidence; stale icons never compete again
     if kind=='precise':self.scheduler.pending[tid]=item
     else:self.fast_pending[tid]=item
     candidates.append(((False,float('inf'),item['enqueued_at']),kind,tid))
  candidates.sort(key=lambda x:x[0]);batch=[];fast=[];ground=None
  if candidates and self.scheduler.tokens>=1.:
   if candidates[0][1]=='ground':
    ground=max(self.ground_pending,key=lambda f:f['source_ts']);self.ground_pending.remove(ground)
    self.memory.event('gpu_dispatch',dict(kind='ground',channel=channel,source_ts=ground['source_ts'],wait_s=now-ground['queued_at'],deadline=candidates[0][0][1]))
   else:
    selected=[]
    for candidate in candidates:
     if candidate[1]=='ground' or len(selected)>=4:break
     selected.append(candidate)
    ids={tid for _,kind,tid in selected if kind=='precise'}
    if ids:batch=self.scheduler.take(now,allowed=ids)
    if ids and not batch:selected=[]
    seen=set()
    for key,kind,tid in selected:
     if kind=='coarse':
      item=self.fast_pending.pop(tid);eid=self.tracker.tracks[tid].get('entity_id',tid)
      if eid in seen:continue
      seen.add(eid);fast.append(item);self.classified_texts.setdefault(eid,set()).add(text_key(item['text']))
     self.memory_pending.pop((kind,tid),None)
     item=self.scheduler.inflight.get(tid) if kind=='precise' else next((i for i in fast if i['track_id']==tid),None)
     if item:self.memory.event('gpu_dispatch',dict(kind=kind,channel=channel,track_id=tid,wait_s=now-item['enqueued_at'],deadline=key[1] if channel=='realtime' else None))
  # At EOF a budget-blocked icon can wait for a new window; otherwise don't drain memory forever.
  done=self.scanner_done and not candidates and not self.ground_pending
  return batch,fast,ground,done,channel
 def accept_board_icon(self,result,item,channel,now):
  track=self.tracker.tracks[result['track_id']];entity=result['entity'];bid=result['board_id']
  view=dict(item['view'],frame_path=item['crop_path']);facet_id=bid+'#icon:'+entity['category']
  semantic=dict(track,entity_id=facet_id,board_id=bid,parent_entity_id=track.get('entity_id',track['track_id']))
  self.classifications.append(dict(track_id=track['track_id'],source_ts=view['source_ts'],view=view,classification=entity['evidence'].get('classification',{}),available=now,stage='board_icon'))
  self.memory.event('board_icon_read',dict(track_id=track['track_id'],board_id=bid,source_ts=view['source_ts'],entity=entity,channel=channel))
  self.precise_results[facet_id]=dict(entity,source_ts=view['source_ts'])
  intents=self.memory.pending()
  if channel=='realtime' and entity['status']=='verified':
   self.hints.hint(semantic,dict(text=entity['canonical_name'],category=entity['category'],confidence=entity['confidence']),intents)
   self.hints.resolve(semantic,entity,intents)
  saved=self.memory.record_understanding(semantic,result,view,now)
  if saved and channel=='realtime' and entity.get('confirmable'):
   for intent in intents:
    if entity_matches(saved,json.loads(intent['rule'])):self.memory.alert_once(intent,saved,view['source_ts'])
 def verify(self):
  try:
   while self.active and time.time()<self.state['deadline']:
    with self.lock:batch,fast,ground,done,channel=self.select_work(time.time())
    if batch or fast:
     jobs=[]
     for item in batch:
      with self.lock:
       current=self.tracker.tracks[item['track']['track_id']];enabled=channel=='realtime' and bool(icon_categories(self.memory.pending()))
       bv,bid,ask=self.board_policy.prepare(current,item['view'],self.tracker.tracks,self.track_categories.get(current.get('entity_id',current['track_id'])),enabled)
       if bid:
        item['view']=bv;current['board_id']=bid
        for v in current['views']:
         if v['frame_id']==bv['frame_id']:v['board_box']=bv['box']
       if ask:self.board_policy.commit(bid,bv)
      job=crop_job(item['track'],item['view']);job.update(icon_question=ask,board_id=bid)
      if ask:
       from icon_split import job_geometry
       job.update(job_geometry(job,item['view'],self.tracker.tracks))
      if bid:self.memory.event('board_precise_job',dict(track_id=item['track']['track_id'],board_id=bid,icon_question=ask,view=bv))
      path=self.folder/'crops'/f"{job['track_id']}-{self.scheduler.attempts[job['track_id']]}.jpg";path.write_bytes(job['jpeg']);item['crop_path']=str(path);jobs.append(job)
     result=self.backend.gpu_batch(jobs,[i['text'] for i in fast]);now=time.time();self.calls.append(result)
     with self.lock:
      if batch:self.scheduler.complete(result['results'],result['gpu_seconds'],now)
      else:self.scheduler.refill(now);self.scheduler.tokens-=result['gpu_seconds'];self.scheduler.used_gpu_s+=result['gpu_seconds']
      for item,classification in zip(fast,result['coarse_results']):
       tid=item['track_id'];track=self.tracker.tracks[tid]
       self.track_categories[track.get('entity_id',tid)]=classification
       self.classifications.append(dict(item,classification=classification,available=now,stage='coarse'));self.memory.event('coarse_classified',self.classifications[-1]);intents=self.memory.pending();
       if channel=='realtime':self.hints.hint(track,classification,intents)
       relevant=any(entity_matches(dict(category=classification['category'],canonical_name=item['text']),json.loads(i['rule']),candidate=True) for i in intents)
       if relevant:
        self.scheduler.offer(track,now,1.)
        if tid in self.scheduler.pending:self.scheduler.pending[tid]['relevance']=1.
      for item,r in zip(batch,result['results']):
       track=self.tracker.tracks[r['track_id']];eid=track.get('entity_id',track['track_id']);view=dict(item['view'],frame_path=item['crop_path'])
       self.track_categories[eid]=r['entity']
       self.precise_results[eid]=dict(r['entity'],source_ts=view['source_ts']);self.precise_results[track['track_id']]=self.precise_results[eid]
       self.classifications.append(dict(track_id=track['track_id'],source_ts=view['source_ts'],view=view,classification=r['entity']['evidence'].get('classification',{}),available=now,stage='precise'))
       self.state.update(processed=self.state['processed']+1,result=dict(frame_id=view['frame_id'],source_ts=view['source_ts'],available=now))
       intents=self.memory.pending()
       if channel=='realtime':
        self.hints.hint(track,dict(text=r['entity'].get('canonical_name',''),confidence=r['entity'].get('confidence',0.),category=r['entity']['category']),intents);self.hints.resolve(track,r['entity'],intents)
       conflict=len(self.hints.entity_evidence.get(eid,set()))>1
       if conflict:self.memory.dispute([t['track_id'] for t in self.tracker.tracks.values() if t.get('entity_id',t['track_id'])==eid])
       safe=copy.deepcopy(r)
       kept=self.hints.best_names.get(eid,{})
       named=any(json.loads(i['rule']).get('canonical_contains') for i in intents)
       if named and kept and not entity_matches(r['entity'],dict(canonical_contains=kept['text'])):
        safe['entity'].update(status='uncertain',canonical_name=kept['text'])
        self.precise_results[eid]=dict(safe['entity'],source_ts=view['source_ts']);self.precise_results[track['track_id']]=self.precise_results[eid]
       if (not self.hints.supported(track,r['entity']) and not any(json.loads(i['rule']).get('canonical_contains') and entity_matches(r['entity'],json.loads(i['rule'])) for i in intents)) or conflict:safe['entity']['status']='uncertain'
       entity=self.memory.record_understanding(track,safe,view)
       if entity and channel=='realtime':
        for intent in intents:
         if entity_matches(entity,json.loads(intent['rule'])):self.memory.alert_once(intent,entity,view['source_ts'])
       self.scheduler.offer(track,now,0.)
     with self.lock:
      for icon in result.get('icon_results',[]):
       item=next(i for i in batch if i['track']['track_id']==icon['track_id']);self.accept_board_icon(icon,item,channel,now)
    elif ground:
     queries=perception_queries(self.memory.pending());raw=Path(ground['original_path']).read_bytes() if ground.get('original_path') else ground['jpeg'];result=self.backend.ground(raw,queries)
     if ground.get('original_size'):
      width,height=ground['original_size']
      for obj in result['objects']:obj['box']=[x*960/width if k%2==0 else x*540/height for k,x in enumerate(obj['box'])]
     self.calls.append(result);self.ground_cache.append(dict(frame_id=ground['frame_id'],source_ts=ground['source_ts'],**result));self.memory.event('grounding',self.ground_cache[-1])
     with self.lock:
      self.icon_budget.charge(time.time(),result['gpu_seconds'])
      self.memory.event('icon_budget',dict(gpu_seconds=result['gpu_seconds'],window_used=self.icon_budget.used(time.time()),window_s=self.icon_budget.config.window_s))
      self.scheduler.refill(time.time());self.scheduler.tokens-=result['gpu_seconds'];self.scheduler.used_gpu_s+=result['gpu_seconds']
      if result['objects']:self.observe(ground,[],[dict(o,kind='object') for o in result['objects']])
      for track in self.tracker.export():
       if track['kind']=='object' and track['views'][-1]['frame_id']==ground['frame_id']:
        self.scheduler.offer(track,time.time(),1.)
        if track['track_id'] in self.scheduler.pending:self.scheduler.pending[track['track_id']]['relevance']=1.
    elif done:break
    else:time.sleep(.04)
  except Exception as exc:
   self.state.update(status='error',error=str(exc),failed=self.state['failed']+1);self.memory.event('inference_error',dict(error=str(exc)));self.active=False;self.mailbox.close()
 def displayed(self,payload):
  at=time.time();self.memory.event('display_ack',dict(payload,received_at=at))
  for alert in self.alerts:
   if alert.get('alert_id')==payload.get('alert_id') and 'hud_source_ts' not in alert:
    alert['hud_wall_s']=at-self.feed_epoch if self.feed_epoch else None;alert['hud_source_ts']=(at-self.feed_epoch)/self.playback_scale if self.feed_epoch else None;alert['displayed_at']=at
  self.state['alert']=next((a for a in self.alerts if 'hud_source_ts' not in a),self.state['alert'])
  self.export()
 def snapshot(self):
  with self.lock:return dict(self.state,dropped=self.mailbox.dropped,buffered_frames=self.mailbox.pending_count(),verification_queue=len(self.scheduler.pending),scanner_done=self.scanner_done,playback_scale=self.playback_scale,intents=self.memory.rows('SELECT * FROM intents'),observations=len(self.tracker.tracks),tracks=len(self.tracker.tracks),**self.hud(self.state.get('source_ts',0)))
 def hud(self,source_ts):
  return overlay_state(self.tracker.tracks,self.precise_results,self.hints.records.values(),self.memory.rows('SELECT * FROM intents'),source_ts)
 def command(self,text):
  compiled=compile_intents(text)
  is_query=any(w in text for w in ['昨天','刚才','看到过','待办','喝什么'])
  if compiled and not is_query:
   for c in compiled:self.memory.add_intent(c,c.get('request',text))
   if any(c['kind'] in ['奶茶店','咖啡店'] for c in compiled):self.memory.set_profile('drink_wish',text)
   answer='记住了，我会留意。'
  else:
   rule=compiled[0]['rule'] if compiled else None;answer=self.memory.query(text,rule=rule,lazy=self.lazy)['answer']
  self.state.update(reply=answer,reply_at=time.time());return answer
 def lazy(self,candidates):
  # Queue to the same single GPU worker; never create a parallel inference lane.
  with self.lock:
   for row in candidates:
    track=self.tracker.tracks.get(row['track_id'])
    if track:self.scheduler.offer(track,time.time(),1.)
  deadline=min(self.state['deadline'],time.time()+15)
  ids={r['track_id'] for r in candidates}
  while self.active and time.time()<deadline:
   with self.lock:
    if not ids.intersection(set(self.scheduler.pending)|set(self.scheduler.inflight)):break
   time.sleep(.05)
 def export(self):
  with self.lock:
   tracks=copy.deepcopy(self.tracker.export());entities=self.memory.rows('SELECT * FROM entities');events=self.memory.rows('SELECT * FROM events')
   for e in entities:e['box']=json.loads(e['box'])
   calls=[c for r in self.calls for c in r.get('calls',[])];data=dict(tracks=tracks,arrival=arrival_statistics(tracks),entities=entities,alerts=self.alerts,gpu_calls=len(calls),gpu_requests=len(self.calls),gpu_seconds=sum(r.get('gpu_seconds',0) for r in self.calls),qa=self.qa,hint_records=list(self.hints.records.values()),classifications=self.classifications,notes=['draft truth','HUD measured on native renderer acknowledgment at server receipt','GPU generation cannot be interrupted; priority applies at next dispatch'],events=events)
   (self.folder/'evaluation-export.json').write_text(json.dumps(data,ensure_ascii=False,indent=2));(self.folder/'ocr-cache.json').write_text(json.dumps(self.ocr_cache,ensure_ascii=False));(self.folder/'ground-cache.json').write_text(json.dumps(self.ground_cache,ensure_ascii=False))
 def stop(self):self.active=False;self.mailbox.close()
