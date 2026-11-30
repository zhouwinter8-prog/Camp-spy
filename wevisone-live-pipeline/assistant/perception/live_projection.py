"""Latest-frame CPU position updates, independent of OCR and semantic voting."""
from pathlib import Path
import threading


def schedule(state):
    from assistant.input.modes import vision_enabled, visual_call
    with state.lock:
        generation=getattr(state,'mode_generation',0)
        latest=getattr(state,'latest',None)
        if (not latest or not vision_enabled(state,generation) or not state.active
                or not hasattr(state.backend,'track') or getattr(state,'projection_busy',False)
                or latest['frame_id']<=getattr(state,'projection_attempted',-1)):
            return
        seeds=[]
        for t in state.entity_table.values():
            if (t.get('ground_verified') or t.get('ground_candidate')) and t.get('views') and 0<latest['source_ts']-t['t_last']<=state.tracker.max_gap:
                v=t['views'][-1]
                seeds.append(dict(track_id=t['track_id'],query=t['query'],position_revision=t.get('position_revision',0),box=v['box'],frame_id=v['frame_id'],jpeg=Path(v['frame_path']).read_bytes()))
        if not seeds:return
        start=min(s['frame_id'] for s in seeds)
        frames=[f for f in getattr(state,'projection_frames',[]) if start<f['frame_id']<=latest['frame_id'] and f.get('mode_generation',0)==generation]
        if not frames:frames=[latest]
        state.projection_busy=True;state.projection_attempted=latest['frame_id']

    def execute():
        try:
            def call():
                if hasattr(state.backend,'track_sequence'):
                    payload=[dict(frame_id=f['frame_id'],source_ts=f['source_ts'],jpeg=Path(f['frame_path']).read_bytes()) for f in frames]
                    return state.backend.track_sequence(payload,seeds)
                return [dict(frame_id=latest['frame_id'],objects=state.backend.track(Path(latest['frame_path']).read_bytes(),seeds))]
            results=visual_call(state,generation,call)
            if results is None:return
            with state.lock:
                if not vision_enabled(state,generation):return
                for result in results:
                    frame=next((f for f in frames if f['frame_id']==result['frame_id']),None)
                    if frame and result.get('objects'):
                        from assistant.perception.observation import observe
                        valid=[o for o in result['objects'] if any(seed['track_id']==o.get('reference_track_id') and seed['position_revision']==state.entity_table.get(seed['track_id'],{}).get('position_revision',0) for seed in seeds)]
                        if valid:observe(state,frame,objects=valid)
                state.memory.event('live_projection',dict(frame_id=latest['frame_id'],positions=sum(len(r.get('objects',[])) for r in results)))
        except Exception as exc:
            state.memory.event('live_projection_failed',dict(frame_id=latest['frame_id'],error=str(exc)))
        finally:
            with state.lock:state.projection_busy=False
            # At most one projection RPC; catch up only when a newer input arrived.
            schedule(state)
    threading.Thread(target=execute,daemon=True).start()
