"""Apply open-target evidence once; expired work remains historical evidence."""
import inspect,time
from pathlib import Path
from assistant.decision.evidence import publish


def candidate(state,request,result,generation):
    from assistant.input.modes import vision_enabled
    with state.lock:
        if not vision_enabled(state,generation):return
        for _,track,payload in state.tracker.update(request,[],result['objects']):
            view=payload.get('view')
            if not view or track['kind']!='object':continue
            obj=next((o for o in result['objects'] if o['query']==track['query']),None)
            if not obj:continue
            track['ground_candidate']=True
            if not obj.get('reference_track_id'):
                track['position_revision']=track.get('position_revision',0)+1
            track['localization_frame']=request['frame_id']
            publish(state,track,dict(canonical_name=obj['visual_reading'],category=obj['category'],confidence=.6,evidence=dict(path='localization_candidate',present=False)),view)
        state.memory.event('localization_candidate',dict(frame_id=request['frame_id'],source_ts=request['source_ts'],objects=result['objects']))
    from assistant.perception.live_projection import schedule
    schedule(state)


def apply_ground(state,request):
    from assistant.input.modes import vision_enabled,visual_call
    generation=request.get('mode_generation',getattr(state,'mode_generation',0))
    if not vision_enabled(state,generation):return
    frames=getattr(state,'localization_frames',set())
    if request['frame_id'] in frames:
        state.memory.event('ground_duplicate_skipped',dict(frame_id=request['frame_id']));return
    frames.add(request['frame_id']);state.localization_frames=frames
    def execute():
        state.ground_inflight=True
        try:
            params=inspect.signature(state.backend.ground).parameters;kwargs={}
            regions=request.get('board_regions')
            if request.get('tracking_seeds') and hasattr(state.backend,'track'):
                seeds=[dict(seed,jpeg=Path(seed['frame_path']).read_bytes()) for seed in request['tracking_seeds']]
                tracked=state.backend.track(Path(request['original_path']).read_bytes(),seeds)
                regions=[dict(box=o['box'],query=o['query'],recheck_target=True,reference_track_id=o.get('reference_track_id')) for o in tracked]
            if 'regions' in params:kwargs['regions']=regions
            if 'targets' in params:kwargs['targets']=request.get('target_specs')
            if 'on_candidate' in params and request.get('channel','realtime')=='realtime':kwargs['on_candidate']=lambda result:candidate(state,request,result,generation)
            return state.backend.ground(Path(request['original_path']).read_bytes(),request['queries'],**kwargs)
        finally:state.ground_inflight=False
    result=visual_call(state,generation,execute)
    if result is None:return
    now=time.time();state.calls.append(result);state.icon_budget.charge(now,result['gpu_seconds'])
    state.ground_cache.append(dict(frame_id=request['frame_id'],source_ts=request['source_ts'],**result));state.memory.event('grounding',state.ground_cache[-1])
    with state.lock:
        state.scheduler.refill(now);state.scheduler.tokens-=result['gpu_seconds'];state.scheduler.used_gpu_s+=result['gpu_seconds']
        if not vision_enabled(state,generation):return
        live=request.get('channel','realtime')=='realtime'
        state.memory_pending.pop(('ground',request['frame_id']),None)
        objects=result['objects']
        rejected={o['query'] for o in result.get('candidates',[]) if not o.get('accepted')}
        for track in state.entity_table.values():
            if (track.get('ground_candidate') and not track.get('ground_verified') and track.get('query') in rejected
                    and any(v['frame_id']==request['frame_id'] for v in track.get('views',[]))):
                state.hints.reject_candidate(track)
                track['ground_candidate']=False
        if live:
            emitted=state.tracker.update(request,[],objects)
            pairs=[(track,payload['view']) for _,track,payload in emitted if payload.get('view') and track['kind']=='object']
        else:
            pairs=[]
            for index,obj in enumerate(objects):
                view=dict(frame_id=request['frame_id'],source_ts=request['source_ts'],box=obj['box'],confidence=obj['confidence'],sharpness=0,quality=0,frame_path=request['original_path'],original_path=request['original_path'],original_size=request['original_size'],coordinate_space='original',text='',reflection=False)
                track=dict(track_id=f"history-ground:{request['frame_id']}:{index}",kind='object',query=obj['query'],t_first=request['source_ts'],t_last=request['source_ts'],views=[view],texts=[],best_view=view,first_readable=request['source_ts'],status='ended')
                pairs.append((track,view))
        followup=False
        for track,view in pairs:
            obj=next((o for o in objects if o['query']==track['query']),None)
            if not obj:continue
            track['ground_verified']=True
            if not obj.get('reference_track_id') and track.get('localization_frame')!=request['frame_id']:
                track['position_revision']=track.get('position_revision',0)+1
            state.memory.save_track(track)
            entity=dict(canonical_name=obj['visual_reading'],category=obj['category'],confidence=obj['confidence'],status='uncertain',direction=obj.get('arrow_direction','未知'),evidence=dict(path='ground_crop_verification',model_frame_id=request['frame_id'],present=True,query=obj['query'],raw=obj.get('raw','')))
            entity,saved=publish(state,track,entity,view,now,'realtime' if live else 'memory')
            track['ground_confirmed']=entity['confirmable'];followup|=not entity['confirmable'] and live
            state.memory.event('ground_verified',dict(track_id=track['track_id'],entity_id=saved['id'] if saved else None,frame_id=request['frame_id'],source_ts=request['source_ts'],confirmed=entity['confirmable'],category=obj['category'],box=view['box'],historical=not live))
        latest=getattr(state,'latest',None)
        # Model evidence belongs to its source frame. Only an independent CPU
        # match can attach that identity to a newer image; it adds no model vote.
        projection_seeds=[dict(track_id=t['track_id'],query=t['query'],box=v['box'],jpeg=Path(request['original_path']).read_bytes()) for t,v in pairs if live]
        available=[f for f in getattr(state,'ocr_cache',[]) if request['frame_id']<f['frame_id'] and f['frame_id'] not in frames]
        if latest and latest['frame_id']>request['frame_id'] and latest['frame_id'] not in frames:available.append(latest)
        if followup and available:
            # Use a nearby independent view to retain identity through camera
            # motion; CPU projection separately supplies the current position.
            next_frame=min(available,key=lambda f:f['frame_id'])
            next_request=dict(request)
            next_request.update({k:v for k,v in next_frame.items() if k not in {'queries','query_tasks','result'}})
            next_request.update(board_regions=[],queued_at=now,followup=True,tracking_seeds=[dict(track_id=t['track_id'],query=t['query'],box=v['box'],frame_path=request['original_path']) for t,v in pairs])
            for old in state.ground_pending:
                state.memory_pending['ground',old['frame_id']]=old
            state.ground_pending[:]=[next_request]
            state.last_visual_queued_frame=max(next_frame['frame_id'],getattr(state,'last_visual_queued_frame',-1))
            state.memory.event('ground_followup',dict(from_frame=request['frame_id'],frame_id=next_frame['frame_id']))
        if not live:state.memory.event('ground_history_retained',dict(frame_id=request['frame_id'],observations=len(pairs)))

    if live and latest and latest['frame_id']>request['frame_id'] and projection_seeds:
        from assistant.perception.live_projection import schedule
        schedule(state)
