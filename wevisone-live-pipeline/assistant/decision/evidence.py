"""Persist perception evidence; all reminder decisions belong to TwoStage.observe."""
import json,time
from assistant.config import CONFIG
from assistant.intents.matching import entity_matches
from assistant.intents.realtime_policy import consensus_name


def publish(state,track,entity,view,now=None,channel='realtime'):
    now=time.time() if now is None else now
    entity=dict(entity,evidence=dict(entity.get('evidence',{})))
    entity['reflection']=bool(view.get('reflection'))
    entity['confidence']=view.get('confidence',entity.get('confidence',0))
    entity=state.hints.observe(track,entity,state.memory.pending(),source_ts=state.state.get('source_ts',track['t_last']),channel=channel)
    eid=track.get('entity_id',track['track_id'])
    state.precise_results[eid]=dict(entity,source_ts=view['source_ts'])
    state.precise_results[track['track_id']]=state.precise_results[eid]
    saved=state.memory.record_understanding(track,dict(track_id=track['track_id'],entity=entity),view,now)
    from assistant.companion import schedule_sync
    schedule_sync(state)
    classification=entity.get('evidence',{}).get('classification',{})
    knowledge=getattr(state,'category_memory',None)
    if knowledge and saved and track.get('kind')=='text' and entity['status']=='verified' and classification and not classification.get('memory_hit') and not classification.get('parse_failed'):
        source=dict(session=state.memory.session_id,entity_id=saved['id'],frame_id=view['frame_id'],source_ts=view['source_ts'],classification=classification)
        if knowledge.remember(entity['canonical_name'],entity['category'],source):
            state.memory.event('category_memory_learned',dict(name=entity['canonical_name'],category=entity['category'],source=source))
    if saved and entity['confirmable']:
        age=state.state.get('source_ts',track['t_last'])-track['views'][-1]['source_ts']
        historical=channel!='realtime' or not 0<=age<=CONFIG['decision']['hud_max_age_s']
        for intent in state.memory.pending():
            if entity_matches(entity,json.loads(intent['rule'])):state.memory.alert_once(intent,saved,view['source_ts'],historical=historical)
        if not historical and hasattr(state,'agent'):
            suggestion=state.agent.suggest(saved)
            if suggestion:state.emit_alert(suggestion)
    return entity,saved


def apply_coarse(state,fast,result,now,channel):
    from assistant.understanding.vision import normalize_reading
    for item,classification in zip(fast,result['coarse_results']):
        track=state.entity_table[item['track_id']];eid=track.get('entity_id',track['track_id'])
        state.track_categories[eid]=classification
        state.classifications.append(dict(item,classification=classification,available=now,stage='coarse'))
        state.memory.event('coarse_classified',state.classifications[-1])
        entity=normalize_reading([item['text']],classification,item['text'])
        entity['evidence']['category_frame_id']=item['view']['frame_id']
        # A cached classification belongs to the same tracked sign. A later
        # truncated OCR fragment must not replace its already read full name.
        cached_name=classification.get('canonical_name','')
        if classification.get('cached') and cached_name:
            from assistant.perception.tracking import text_similarity
            if (text_similarity(item['text'],cached_name)>=CONFIG['perception']['coarse_similarity']
                    and any(cached_name in v.get('text','') for v in track.get('views',[]))):
                entity['canonical_name']=cached_name
        entity['canonical_name']=consensus_name(track,entity['canonical_name'])
        publish(state,track,entity,item['view'],now,channel)


def apply_precise(state,batch,result,now,channel):
    for item,reading in zip(batch,result['results']):
        track=state.entity_table[reading['track_id']];view=dict(item['view'],evidence_crop=item.get('crop_path'))
        state.track_categories[track.get('entity_id',track['track_id'])]=reading['entity']
        state.classifications.append(dict(track_id=track['track_id'],source_ts=view['source_ts'],view=view,classification=reading['entity'].get('evidence',{}).get('classification',{}),available=now,stage='precise'))
        state.state.update(processed=state.state['processed']+1,result=dict(frame_id=view['frame_id'],source_ts=view['source_ts'],available=now))
        publish(state,track,reading['entity'],view,now,channel)
        track['precise_offered']=True


def apply_named_ocr(state,track,view):
    if track.get('kind')!='text':return
    # Preserve every reading, including low-confidence or unclassified names.
    prior=state.track_categories.get(track.get('entity_id',track['track_id']),{})
    from assistant.intents.realtime_policy import best_reading
    text=best_reading(track).get('text') or view.get('text','')
    name=prior.get('canonical_name','')
    if name:
        from assistant.perception.tracking import text_similarity
        if text_similarity(text,name)>=CONFIG['perception']['coarse_similarity'] and any(name in v.get('text','') for v in track.get('views',[])):
            text=consensus_name(track,name)
    entity=dict(canonical_name=text,category=prior.get('category','未知'),confidence=view.get('confidence',0),status='uncertain',direction='未知',evidence=dict(path='original_ppocr',ocr_labels=[text],raw_confidence=view.get('confidence',0)))
    publish(state,track,entity,view)


def accept_board_icon(state,result,item,channel,now):
    # Legacy cached board facets enter the same decision point.
    track=state.entity_table[result['track_id']]
    publish(state,track,result['entity'],item['view'],now,channel)
