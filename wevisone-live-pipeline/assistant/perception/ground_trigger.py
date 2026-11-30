"""Demand-driven open-object requests; no category allowlist or periodic scout."""
import json
from assistant.perception.board_icon import board_candidate


def query_tasks(intents):
    result=[]
    for intent in intents:
        rule=json.loads(intent['rule']) if isinstance(intent['rule'],str) else intent['rule']
        queries=json.loads(intent['queries']) if isinstance(intent.get('queries'),str) else intent.get('queries',[])
        kind=rule.get('target_kind')
        category=next(iter(rule.get('categories',[])),'物品')
        from assistant.understanding.text_classifier import TAXONOMY
        if kind in {'name','category'} and TAXONOMY.get(category,{}).get('visual_kind')!='icon':continue
        if TAXONOMY.get(category,{}).get('visual_kind')=='icon':queries=TAXONOMY[category].get('queries') or queries
        for query in queries:
            object_type='icon' if TAXONOMY.get(category,{}).get('visual_kind')=='icon' else kind or 'object'
            result.append(dict(intent_id=intent['id'],category=category,query=query,target=rule.get('target') or rule.get('canonical_contains') or intent['kind'],object_type=object_type))
    return result


def current_boards(tracks,frame_id,categories=None):
    categories=categories or {}
    return [t for t in tracks.values() if t.get('views') and t['views'][-1]['frame_id']==frame_id and board_candidate(t,categories.get(t.get('entity_id',t['track_id'])))]


def trigger(frame,tracks,intents,categories=None):
    tasks=query_tasks(intents)
    if not tasks:return None
    boards=current_boards(tracks,frame['frame_id'],categories)
    return dict(frame,queries=list(dict.fromkeys(t['query'] for t in tasks)),query_tasks=tasks,board_track_ids=[t['track_id'] for t in boards])


def request_deadline(request,tracks,epoch=None,scale=None):
    from assistant.scheduling.queue import departure_source
    related=[tracks[tid] for tid in request.get('board_track_ids',[]) if tid in tracks]
    return min((departure_source(t) for t in related),default=request['source_ts']+next(iter(tracks.values()),{}).get('max_gap',5))


def queue_board(state,frame,now):
    if frame['frame_id']<=getattr(state,'last_visual_queued_frame',-1):return False
    # Finish the independent second-frame check before replacing it with a scout.
    if any(r.get('followup') for r in state.ground_pending):return False
    tasks=query_tasks(state.memory.pending())
    if not tasks:return False
    # Once independently confirmed and still CPU-followed, no new semantic
    # localization is needed. Losing the target permits a new scene search.
    visible_confirmed={t.get('query') for t in state.entity_table.values() if t.get('ground_confirmed') and t.get('views') and t['views'][-1]['frame_id']==frame['frame_id']}
    tasks=[t for t in tasks if t['query'] not in visible_confirmed]
    if not tasks:return False
    signature=tuple((t['intent_id'],t['query']) for t in tasks)
    tracked=[t for t in state.entity_table.values() if t.get('ground_verified') and not t.get('ground_confirmed') and t.get('views') and t['views'][-1]['frame_id']==frame['frame_id'] and any(q['query']==t.get('query') for q in tasks)]
    new_task=signature!=getattr(state,'visual_signature',None)
    changed=bool(frame.get('visual_change'))
    if not (new_task or changed or tracked):return False
    if frame['frame_id'] in getattr(state,'localization_frames',set()) or any(r['frame_id']==frame['frame_id'] for r in state.ground_pending):return False
    state.visual_signature=signature
    state.last_visual_queued_frame=frame['frame_id']
    request=trigger(frame,state.entity_table,state.memory.pending(),state.track_categories)
    request.update(queries=list(dict.fromkeys(t['query'] for t in tasks)),query_tasks=tasks)
    queued_at=min((r.get('queued_at',now) for r in state.ground_pending),default=now)
    request.update(board_trigger=True,queued_at=queued_at,visual_scout=not tracked,board_ids=[],board_regions=[],target_specs=tasks)
    if tracked:
        request['board_regions']=[dict(box=t['views'][-1]['box'],recheck_target=True,query=t['query']) for t in tracked]
    for old in state.ground_pending:
        state.memory_pending['ground',old['frame_id']]=old
        state.memory.event('ground_superseded',dict(frame_id=old['frame_id'],retained_in_memory=True))
    state.ground_pending[:]=[request]
    state.memory.event('visual_trigger',dict(frame_id=frame['frame_id'],source_ts=frame['source_ts'],queries=request['queries'],reason='tracked target recheck' if tracked else 'new task' if new_task else 'scene change'))
    return True


def target_board_ids(request,box):
    return []
