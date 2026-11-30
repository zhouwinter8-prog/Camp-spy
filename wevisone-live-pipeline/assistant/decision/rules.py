"""The only reminder admission point. Perception supplies evidence, never vetoes."""
import json,time
from assistant.config import CONFIG
from assistant.intents.matching import entity_matches
from assistant.intents.realtime_policy import best_reading,reading_rank
from assistant.scheduling.queue import departure_source
from assistant.understanding.text_classifier import confirmation_supported

class TwoStage:
    def __init__(self,event,emit,timeout_s=CONFIG['decision']['hint_timeout_s']):
        self.event=event;self.emit=emit;self.timeout_s=timeout_s
        self.records={};self.confirmed=set();self.entity_evidence={};self.best_names={};self.category_words={}
        self.votes={};self.counter=0;self.run_id=time.time_ns()

    def _alert(self,record,stage,text,entity=None):
        self.counter+=1;entity=entity or {}
        payload=dict(alert_id=f'r2:{self.run_id}:{self.counter}',stage=stage,text=text[:12],created=time.time(),intent=record['intent_id'],track_ids=[record['track_id']],canonical_name=entity.get('canonical_name',record.get('coarse_text','')),category=entity.get('category',record['category']),source_ts=record['source_ts'],hint_key=record['key'])
        payload['historical']=bool(record.get('historical'))
        if payload['historical']:payload['track_ids']=[]
        self.emit(payload);return payload

    def observe(self,track,entity,intents,*,source_ts=None,channel='realtime'):
        """Hint on a candidate; confirm exact strong OCR or independent frames.

        OCR confidence, reflection, word cues, semantic votes and departure are
        recorded together here. Word cues are supporting evidence, never a gate.
        """
        eid=track.get('entity_id',track['track_id']);views=track.get('views',[])
        latest=views[-1] if views else track['best_view'];clock=track['t_last'] if source_ts is None else source_ts
        obj=track.get('kind')=='object';evidence=entity.setdefault('evidence',{})
        label=entity.get('canonical_name') or best_reading(track).get('text','')
        confidence=max((v.get('confidence',0) for v in views if not v.get('reflection')),default=entity.get('confidence',0))
        votes=self.votes.setdefault(eid,{})
        if obj:
            frame_id=evidence.get('model_frame_id')
            if frame_id is not None and evidence.get('present') is True:votes[frame_id]=entity.get('category','未知')
            frames=len(votes)
        else:
            from assistant.perception.tracking import text_similarity
            classification=evidence.get('classification',{})
            memory_name=classification.get('memory_name') if classification.get('memory_hit') else None
            if memory_name:
                from assistant.memory.categories import matches_name
                strong=[v for v in views if not v.get('reflection') and v.get('confidence',0)>=CONFIG['perception']['readable_confidence'] and matches_name(v.get('text',''),memory_name)]
            else:
                strong=[v for v in views if not v.get('reflection') and v.get('confidence',0)>=CONFIG['perception']['precise_below_confidence'] and text_similarity(v.get('text',''),label)>=CONFIG['perception']['coarse_similarity']]
            frames=len({v['frame_id'] for v in strong})
            vote_frame=evidence.get('category_frame_id',latest['frame_id'])
            if entity.get('category','未知')!='未知':votes[vote_frame]=entity['category']
        categories={v for v in votes.values() if v!='未知'}
        self.entity_evidence[eid]=categories
        conflict=len(categories)>1
        reflected=bool(views) and all(v.get('reflection') for v in views)
        cue=confirmation_supported(label,entity.get('category','未知'))
        eligible=bool(label) and not reflected and confidence>=CONFIG['perception']['readable_confidence']
        # An exact requested name read by OCR can stand on its own. Model
        # presence booleans and template-match scores are not OCR certainty.
        from assistant.perception.tracking import normalize
        rules=[json.loads(i['rule']) if isinstance(i['rule'],str) else i['rule'] for i in intents]
        requested_names=[r.get('canonical_contains') or (r.get('target') if r.get('target_kind') in {'name','category'} else '') for r in rules]
        direct_name=(not obj and evidence.get('path')=='original_ppocr'
                     and not latest.get('reflection')
                     and latest.get('confidence',0)>=CONFIG['decision']['direct_name_confidence']
                     and any(len(normalize(name or ''))>=2
                             and normalize(name) in normalize(latest.get('text',''))
                             and normalize(name) in normalize(label)
                             for name in requested_names))
        confirmed=eligible and (frames>=2 or direct_name) and not conflict
        # Evidence remains retrievable even if no current task matches it.
        result=dict(entity,canonical_name=label,status='verified' if confirmed else 'uncertain',confirmable=confirmed,confidence=confidence)
        result['evidence']=dict(evidence,independent_frames=frames,direct_name=direct_name,word_cue=cue,reflection_only=reflected,category_conflict=conflict)
        self.best_names[eid]=dict(text=label,confidence=confidence,rank=reading_rank(label,confidence),category=result['category'])
        live=channel=='realtime' and 0<=clock-latest['source_ts']<=CONFIG['decision']['hud_max_age_s']
        for intent in intents:
            rule=json.loads(intent['rule']) if isinstance(intent['rule'],str) else intent['rule']
            matched=entity_matches(result,rule,candidate=not confirmed)
            reason='confirmed' if confirmed else 'needs_second_frame' if eligible else 'reflection_only' if reflected else 'unreadable'
            if not matched:reason='target_mismatch'
            elif not live:reason='historical_confirmed' if confirmed else 'historical_only'
            decision=dict(entity_id=eid,track_id=track['track_id'],intent_id=intent['id'],frame_id=latest['frame_id'],source_ts=latest['source_ts'],current_source_ts=clock,confidence=confidence,independent_frames=frames,word_cue=cue,category_conflict=conflict,remaining_source_s=departure_source(track)-clock,decision=reason)
            self.event('reminder_decision',decision)
            key=f"{intent['id']}:{eid}"
            prior=self.records.get(key)
            if live and prior and prior['outcome'] in {'pending','confirmed'} and (conflict or (not matched and entity.get('category','未知')!='未知')):
                prior.update(outcome='retracted',resolved_at=time.time())
                self._alert(prior,'retract','证据冲突，撤回提示',result)
            if not matched or not eligible:continue
            if not live:
                # Even a delayed first candidate is useful as text. It does not
                # assert a current location; a newer matched view may add a box.
                if not confirmed and channel=='realtime' and clock>=latest['source_ts'] and prior is None:
                    record=dict(key=key,track_id=track['track_id'],entity_id=eid,intent_id=intent['id'],rule=rule,category=result['category'],coarse_text=label,source_ts=latest['source_ts'],created=time.time(),created_source=clock,outcome='pending',historical=True)
                    self.records[key]=record
                    record['hint_alert_id']=self._alert(record,'hint','刚才可能看到'+label,result)['alert_id']
                    self.event('hint_started',record.copy())
                if confirmed and (intent['id'],eid) not in self.confirmed:
                    record=dict(key=key,track_id=track['track_id'],entity_id=eid,intent_id=intent['id'],rule=rule,category=result['category'],coarse_text=label,source_ts=latest['source_ts'],created=time.time(),created_source=clock,outcome='confirmed',confirmed_source=latest['source_ts'],historical=True)
                    self.records[key]=record
                    self._alert(record,'confirm','刚才看到'+label,result)
                    self.confirmed.add((intent['id'],eid))
                    self.event('hint_resolved',record.copy())
                continue
            key=f"{intent['id']}:{eid}";record=self.records.get(key)
            if record is None:
                record=dict(key=key,track_id=track['track_id'],entity_id=eid,intent_id=intent['id'],rule=rule,category=result['category'],coarse_text=label,source_ts=latest['source_ts'],created=time.time(),created_source=clock,outcome='pending')
                self.records[key]=record
                box=latest['box'];width=latest.get('original_size',(960,540))[0]
                direction='左前方' if (box[0]+box[2])/2<width/3 else '右前方' if (box[0]+box[2])/2>width*2/3 else '前方'
                if not confirmed:
                    record['hint_alert_id']=self._alert(record,'hint',direction+'可能有'+(rule.get('target') or rule.get('canonical_contains') or result['category']),result)['alert_id']
                    self.event('hint_started',record.copy())
            record['last_seen_source']=track['t_last']
            record.update(historical=False,source_ts=latest['source_ts'],track_id=track['track_id'])
            if confirmed and record['outcome']!='confirmed':
                record.update(outcome='confirmed',resolved_at=time.time(),confirmed_source=clock,coarse_text=label)
                identity=(intent['id'],eid)
                if identity not in self.confirmed:
                    self._alert(record,'confirm','确认：'+label,result);self.confirmed.add(identity)
                self.event('hint_resolved',record.copy())
            elif conflict and record['outcome']=='confirmed':
                record.update(outcome='retracted',resolved_at=time.time());self._alert(record,'retract','证据冲突，撤回确认',result)
        return result

    def hint(self,track,classification,intents,now=None):
        return self.observe(track,dict(category=classification.get('category','未知'),canonical_name=classification.get('text',''),confidence=classification.get('confidence',0),evidence={}),intents)
    def resolve(self,track,entity,intents):return self.observe(track,entity,intents)
    def supported(self,track,entity):return entity.get('evidence',{}).get('independent_frames',entity.get('evidence',{}).get('visual_consensus',0))>=2
    def conflicted(self,eid):return len(self.entity_evidence.get(eid,set()))>1
    def best_name(self,eid):return self.best_names.get(eid,{})
    def records_view(self):return self.records.values()
    def reject_candidate(self,track):
        eid=track.get('entity_id',track['track_id'])
        for record in self.records.values():
            if record.get('entity_id')==eid and record['outcome']=='pending':
                record.update(outcome='retracted',resolved_at=time.time())
                self._alert(record,'retract','候选未通过核验')
                self.event('hint_resolved',record.copy())
    def expire(self,now=None,final=False):
        if not final:return
        for record in self.records.values():
            if record['outcome']=='pending':
                record.update(outcome='timeout',resolved_at=time.time(),timed_out=True);self.event('hint_resolved',record.copy())
