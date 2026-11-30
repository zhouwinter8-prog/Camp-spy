from assistant.contracts import BackendPort, MemoryPort, DecisionPort, TrackerPort, QueuePort, Track, Evidence, Reminder, Frame
from assistant.contracts import Frame
from assistant.config import CONFIG
from assistant.perception.ground_trigger import queue_board
'Layer service. Context declares the canonical stores and callbacks it consumes.'
import copy
import json
import time
from assistant.perception.tracking import text_similarity
from assistant.understanding.text_classifier import text_key
from assistant.intents.matching import coarse_relevance, perception_queries
from assistant.intents.realtime_policy import best_reading
from assistant.perception.board_icon import board_candidate, icon_categories
from typing import Any, Protocol

class Context(Protocol):
    _queue_ground: Any
    blind_icons: Any
    board_policy: Any
    classified_texts: Any
    entity_table: dict[str, Track]
    fast_pending: Any
    ground_pending: list[Frame]
    has_board_candidates: Any
    hints: DecisionPort
    icon_budget: Any
    last_ground: Any
    memory: MemoryPort
    precise_results: dict[str, Evidence]
    scheduler: QueuePort
    state: dict
    track_categories: Any
    tracker: TrackerPort

def has_board_candidates(state: Context, source_ts=None):
    source_ts = state.state.get('source_ts', 0) if source_ts is None else source_ts
    return any((0 <= source_ts - t['t_last'] <= state.tracker.max_gap and board_candidate(t, state.track_categories.get(t.get('entity_id', t['track_id']))) for t in state.entity_table.values()))

def _queue_ground(state,frame,now,reason):
    # Open objects can be localized immediately. Waiting for dense-page OCR
    # first can consume the entire time that an object remains in view.
    frame['visual_change']=True
    from assistant.perception.ground_trigger import query_tasks
    tasks=query_tasks(state.memory.pending())
    if tasks and any(t['object_type']!='icon' for t in tasks):
        queue_board(state,frame,now)


def observe(state: Context, frame: Frame, texts=(), objects=()):
    for _, track, payload in state.tracker.update(frame, texts, objects):
        state.memory.save_track(track)
        if track.get('ground_verified') or track.get('ground_candidate'):
            from assistant.decision.evidence import publish
            prior=state.precise_results.get(track.get('entity_id',track['track_id']))
            if prior and payload.get('view'):
                publish(state,track,prior,payload['view'])
            continue
        eid = track.get('entity_id', track['track_id'])
        from assistant.decision.evidence import apply_named_ocr
        if payload.get('view'):
            apply_named_ocr(state, track, payload['view'])
        reading = best_reading(track)
        track['best_text'] = reading
        if payload.get('view') and track['kind']=='text':
            view=track['views'][-1];text=reading.get('text') or view.get('text','')
            knowledge=getattr(state,'category_memory',None)
            remembered=knowledge.lookup(text) if knowledge and not view.get('reflection') else None
            if remembered:
                from assistant.decision.evidence import apply_coarse
                item=dict(track_id=track['track_id'],text=text,source_ts=view['source_ts'],view=copy.deepcopy(view),enqueued_at=time.time())
                category=dict(text=text,canonical_name=remembered['name'],category=remembered['category'],memory_name=remembered['name'],memory_source=remembered['source'],memory_hit=True,cached=True,parse_failed=False)
                apply_coarse(state,[item],dict(coarse_results=[category]),time.time(),'realtime')
                state.fast_pending.pop(track['track_id'],None)
                state.scheduler.pending.pop(track['track_id'],None)
                state.classified_texts.setdefault(eid,set()).add(text_key(text))
                state.memory.event('category_memory_hit',dict(track_id=track['track_id'],source_ts=view['source_ts'],**remembered))
                continue
            prior=state.track_categories.get(eid)
            if prior:
                from assistant.decision.evidence import apply_coarse
                item=dict(track_id=track['track_id'],text=text,source_ts=view['source_ts'],view=copy.deepcopy(view),enqueued_at=time.time())
                apply_coarse(state,[item],dict(coarse_results=[dict(prior,text=text,cached=True)]),time.time(),'realtime')
            if text and not any(text_similarity(text,old)>=CONFIG['perception']['coarse_similarity'] for old in state.classified_texts.get(eid,set())):
                queued=state.fast_pending.get(track['track_id'],{}).get('enqueued_at',time.time())
                state.fast_pending[track['track_id']]=dict(track_id=track['track_id'],text=text,source_ts=view['source_ts'],view=copy.deepcopy(view),enqueued_at=queued)
            if view.get('confidence',0)<CONFIG['perception']['precise_below_confidence'] and not track.get('precise_offered'):
                state.scheduler.offer(track,time.time(),coarse_relevance(track,state.memory.pending()))

    queue_board(state,frame,time.time())


def precise_relevant(track, intents):
    """Reserve real-time re-reading for current task clues; retain other OCR in memory."""
    if coarse_relevance(track, intents) >= .55:
        return True
    from assistant.understanding.text_classifier import TAXONOMY
    text = ' '.join(v.get('text','') for v in track.get('texts',[])).casefold()
    categories = [c for i in intents for c in json.loads(i['rule']).get('categories',[])]
    return any(word.casefold() in text for c in categories for word in TAXONOMY.get(c,{}).get('descriptors',[]))
