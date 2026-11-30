"""Hint lifecycle and semantic confirmation, independent of renderer/backend."""
import time
from intents import entity_matches
from text_classifier import confirmation_supported
from realtime_policy import reading_rank
class TwoStage:
 def __init__(self,event,emit,timeout_s=8.):
  self.records={};self.event=event;self.emit=emit;self.timeout_s=timeout_s;self.counter=0;self.confirmed=set();self.entity_evidence={};self.best_names={};self.category_words={}
 def _alert(self,record,stage,text,entity=None):
  self.counter+=1;now=time.time();payload=dict(alert_id=f"r2:{self.counter}",stage=stage,text=text,created=now,intent=record['intent_id'],track_ids=[record['track_id']],canonical_name=(entity or {}).get('canonical_name',record.get('coarse_text','')),category=(entity or {}).get('category',record['category']),source_ts=record['source_ts'],hint_key=record['key'])
  self.emit(payload);return payload
 def hint(self,track,classification,intents,now=None):
  import json
  now=time.time() if now is None else now
  entity=dict(category=classification['category'],canonical_name=classification['text'])
  eid=track.get('entity_id',track['track_id']);rank=reading_rank(classification['text'],classification.get('confidence',0.))
  if rank>self.best_names.get(eid,{}).get('rank',-1):self.best_names[eid]=dict(text=classification['text'],confidence=classification.get('confidence',0.),rank=rank,category=classification['category'])
  if confirmation_supported(classification['text'],classification['category']):self.category_words.setdefault(eid,set()).add(classification['category'])
  for intent in intents:
   rule=json.loads(intent['rule']) if isinstance(intent['rule'],str) else intent['rule']
   if not entity_matches(entity,rule,candidate=True):continue
   key=f"{intent['id']}:{track.get('entity_id',track['track_id'])}"
   if key in self.records:continue
   box=track['views'][-1]['box'];cx=(box[0]+box[2])/2;direction='左前方' if cx<320 else '右前方' if cx>640 else '前方'
   r=dict(key=key,track_id=track['track_id'],entity_id=track.get('entity_id',track['track_id']),intent_id=intent['id'],rule=rule,category=classification['category'],coarse_text=classification['text'],source_ts=track['views'][-1]['source_ts'],created=now,outcome='pending',board_id=track.get('board_id') if track.get('parent_entity_id') else None,parent_entity_id=track.get('parent_entity_id'))
   target=rule.get('canonical_contains') or classification['category']
   self.records[key]=r;r['hint_alert_id']=self._alert(r,'hint',direction+'可能有'+target+'。')['alert_id'];self.event('hint_started',r.copy())
 def resolve(self,track,entity,intents):
  import json
  for intent in intents:
   rule=json.loads(intent['rule']) if isinstance(intent['rule'],str) else intent['rule'];key=f"{intent['id']}:{track.get('entity_id',track['track_id'])}";record=self.records.get(key)
   eid=track.get('entity_id',track['track_id'])
   if rule.get('canonical_contains') and record:
    best=self.best_names.get(eid,{})
    text=(entity or {}).get('canonical_name') or ' '.join((entity or {}).get('evidence',{}).get('ocr_labels',[]))
    rank=reading_rank(text,(entity or {}).get('confidence',0.))
    if not entity or entity.get('status')!='verified' or not entity_matches(entity,rule):
     record.update(reason='weaker or conflicting name reading retained as candidate')
     self.event('name_evidence_retained',dict(entity_id=eid,best=best,incoming=text))
     continue
   prior=self.entity_evidence.get(eid,set())
   if entity and entity.get('status')=='verified':prior.add(entity['category']);self.entity_evidence[eid]=prior
   conflict=len(prior)>1
   matched=entity and entity['status']=='verified' and (self.supported(track,entity) or rule.get('canonical_contains') and entity_matches(entity,rule)) and not conflict and entity_matches(entity,rule)
   if conflict:
    for existing in self.records.values():
     if existing.get('entity_id',existing['track_id'])==eid and existing['outcome']=='confirmed':
      existing.update(outcome='retracted',resolved_at=time.time());self._alert(existing,'retract','同一实体证据冲突，撤回确认。');self.event('hint_resolved',existing.copy())
   if matched:
    if record and record['outcome']=='confirmed':continue
    if not record:
     record=dict(key=key,track_id=track['track_id'],entity_id=track.get('entity_id',track['track_id']),intent_id=intent['id'],rule=rule,category=entity['category'],source_ts=track['t_last'],created=time.time(),outcome='no_hint');self.records[key]=record
    record.update(outcome='confirmed',resolved_at=time.time())
    identity=(intent['id'],entity['canonical_name'],entity['category'])
    if identity not in self.confirmed:self._alert(record,'confirm','确认：'+entity['canonical_name']+'。',entity);self.confirmed.add(identity)
    self.event('hint_resolved',record.copy())
   elif record and record['outcome']=='pending' and entity and entity['category']!='未知' and not entity_matches(entity,rule):
    record.update(outcome='retracted',resolved_at=time.time());self._alert(record,'retract','撤回刚才的提示，精读后类别不符。');self.event('hint_resolved',record.copy())
 def supported(self,track,entity):
  eid=track.get('entity_id',track['track_id'])
  return bool(confirmation_supported(entity.get('canonical_name',''),entity['category']) or entity.get('category') in self.category_words.get(eid,set()))
 def expire(self,now=None,final=False):
  now=time.time() if now is None else now
  for r in self.records.values():
   if r['outcome']=='pending' and (final or now-r['created']>=self.timeout_s):
    r.update(outcome='timeout',resolved_at=now,timed_out=True);self.event('hint_resolved',r.copy());self._alert(r,'timeout','刚才的提示暂未确认。')
