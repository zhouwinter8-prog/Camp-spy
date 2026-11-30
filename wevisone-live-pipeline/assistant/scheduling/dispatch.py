from assistant.contracts import BackendPort, MemoryPort, DecisionPort, TrackerPort, QueuePort, Track, Evidence, Reminder, Frame
from assistant.config import CONFIG
from assistant.perception.ground_trigger import request_deadline, query_tasks
'Layer service. Context declares the canonical stores and callbacks it consumes.'
from assistant.perception.tracking import text_similarity
from assistant.scheduling.queue import deadline_key
from assistant.understanding.text_classifier import text_key
from assistant.perception.board_icon import icon_categories
from typing import Any, Protocol

class Context(Protocol):
    calls: list[dict]
    classified_texts: Any
    entity_table: dict[str, Track]
    expired_keys: Any
    fast_pending: Any
    feed_epoch: float | None
    ground_pending: list[Frame]
    has_board_candidates: Any
    hints: DecisionPort
    icon_budget: Any
    memory: MemoryPort
    memory_pending: Any
    playback_scale: float
    scanner_done: bool
    scheduler: QueuePort
    state: dict
    tracker: TrackerPort

def select_work(state: Context, now):
    from assistant.input.modes import vision_enabled
    if not vision_enabled(state):
        return [], [], None, state.scanner_done, 'realtime'
    source_now=float(state.state.get('source_ts',0))
    state.hints.expire(source_now)
    state.scheduler.refill(now)
    epoch = 0
    state.scheduler.feed_epoch = epoch
    state.scheduler.playback_scale = 1.0
    candidates = []
    for kind, pending in [('precise', state.scheduler.pending), ('coarse', state.fast_pending)]:
        for tid, item in list(pending.items()):
            track = state.entity_table[tid]
            eid = track.get('entity_id', tid)
            if kind == 'coarse' and any((text_similarity(item['text'], old) >= 0.55 for old in state.classified_texts.get(eid, set()))):
                pending.pop(tid)
                continue
            from assistant.intents.matching import coarse_relevance
            relevance=coarse_relevance(track,state.memory.pending())
            key = deadline_key(track, 0, 1.0, item['enqueued_at'], relevance)
            if key[1] <= source_now:
                state.memory_pending[kind, tid] = pending.pop(tid)
                expired = (kind, tid)
                if expired not in state.expired_keys:
                    state.expired_keys.add(expired)
                    state.memory.event('realtime_expired', dict(kind=kind, track_id=tid, deadline=key[1], at=now, retained_in_memory=True))
            else:
                state.memory_pending.pop((kind, tid), None)
                # Repeated scene scouting must not starve text classification:
                # a shop's category is unknown until this small call completes.
                # Keep the original wait age while replacing its OCR payload.
                if kind=='coarse' and now-item['enqueued_at']>=CONFIG['scheduler']['low_priority_delay_s']:
                    key=(False,min(key[1],source_now),item['enqueued_at'])
                candidates.append((key, kind, tid))
    active_queries={t['query'] for t in query_tasks(state.memory.pending())}
    for g in list(state.ground_pending):
        if g.get('board_trigger') and not active_queries.intersection(g['queries']):
            state.ground_pending.remove(g)
            state.memory.event('ground_cancelled',dict(frame_id=g['frame_id'],reason='task fulfilled'))
            continue
        if g.get('board_trigger'):
            g['queries']=[q for q in g['queries'] if q in active_queries]
        deadline = request_deadline(g,state.entity_table) if g.get('board_trigger') else g['source_ts'] + state.tracker.max_gap
        if g.get('channel')!='memory' and deadline <= source_now:
            state.ground_pending.remove(g)
            state.memory.event('realtime_expired', dict(kind='ground', source_ts=g['source_ts'], deadline=deadline, at=now, retained_in_memory=True))
            state.memory_pending['ground', g['frame_id']] = g
    if state.ground_pending and not state.ground_inflight:
        g = max(state.ground_pending, key=lambda f: f['source_ts'])
        deadline = request_deadline(g,state.entity_table) if g.get('board_trigger') else g['source_ts'] + state.tracker.max_gap
        priority_deadline=min(deadline,source_now-1) if now-g['queued_at']>=CONFIG['scheduler']['low_priority_delay_s'] else deadline
        candidates.append(((False, priority_deadline, g['queued_at']), 'ground', g['frame_id']))
    channel = 'realtime'
    if not candidates and state.memory_pending:
        duration = state.state.get('source_ts',0) + CONFIG['input']['frame_interval_s']
        remaining = duration * CONFIG['scheduler']['idle_fraction'] - sum((r.get('gpu_seconds', 0.0) for r in state.calls))
        if remaining >= max(state.scheduler.estimate.values()):
            channel = 'memory'
            for (kind, tid), item in list(state.memory_pending.items()):
                if kind == 'ground':
                    if state.ground_inflight or any(c[1]=='ground' for c in candidates):continue
                    state.ground_pending.append(dict(item,channel='memory'))
                    candidates.append(((False,float('inf'),item['queued_at']),'ground',tid))
                    state.memory_pending.pop((kind,tid),None)
                    continue
                if kind == 'precise':
                    state.scheduler.pending[tid] = item
                else:
                    state.fast_pending[tid] = item
                candidates.append(((False, float('inf'), item['enqueued_at']), kind, tid))
    candidates.sort(key=lambda x: x[0])
    batch = []
    fast = []
    ground = None
    if candidates and state.scheduler.tokens >= CONFIG['scheduler']['min_dispatch_tokens']:
        if candidates[0][1] == 'ground':
            ground = next(g for g in state.ground_pending if g['frame_id']==candidates[0][2])
            ground['channel']=channel
            state.ground_pending.remove(ground)
            state.memory.event('gpu_dispatch', dict(kind='ground', channel=channel, source_ts=ground['source_ts'], wait_s=now - ground['queued_at'], deadline=candidates[0][0][1]))
        else:
            selected = []
            for candidate in candidates:
                if candidate[1] == 'ground' or len(selected) >= 4:
                    break
                selected.append(candidate)
            ids = {tid for _, kind, tid in selected if kind == 'precise'}
            if ids:
                batch = state.scheduler.take(now, allowed=ids)
            if ids and (not batch):
                selected = []
            seen = set()
            for key, kind, tid in selected:
                if kind == 'coarse':
                    item = state.fast_pending.pop(tid)
                    eid = state.entity_table[tid].get('entity_id', tid)
                    if eid in seen:
                        continue
                    seen.add(eid)
                    fast.append(item)
                    state.classified_texts.setdefault(eid, set()).add(text_key(item['text']))
                state.memory_pending.pop((kind, tid), None)
                item = state.scheduler.inflight.get(tid) if kind == 'precise' else next((i for i in fast if i['track_id'] == tid), None)
                if item:
                    state.memory.event('gpu_dispatch', dict(kind=kind, channel=channel, track_id=tid, wait_s=now - item['enqueued_at'], deadline=key[1] if channel == 'realtime' else None))
    done = state.scanner_done and (not candidates) and (not state.ground_pending)
    return (batch, fast, ground, done, channel)
