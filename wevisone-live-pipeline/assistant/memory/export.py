from assistant.contracts import BackendPort, MemoryPort, DecisionPort, TrackerPort, QueuePort, Track, Evidence, Reminder, Frame
"""Layer service. Context declares the canonical stores and callbacks it consumes."""
import copy
import json
from assistant.perception.tracking import arrival_statistics
from typing import Any, Protocol

class Context(Protocol):
    alerts: list[Reminder]
    calls: list[dict]
    classifications: list[dict]
    entity_table: dict[str, Track]
    folder: Any
    ground_cache: list[dict]
    hints: DecisionPort
    hud: Any
    lock: Any
    mailbox: Any
    memory: MemoryPort
    ocr_cache: list[dict]
    playback_scale: float
    qa: Any
    scanner_done: bool
    scheduler: QueuePort
    state: dict
    tracker: TrackerPort

def export(state: Context):
    (state.folder / 'gpu-service.json').write_text(json.dumps(state.calls, ensure_ascii=False, indent=2))
    with state.lock:
        tracks = copy.deepcopy(state.tracker.export())
        entities = state.memory.rows('SELECT * FROM entities')
        events = state.memory.rows('SELECT * FROM events')
        for e in entities:
            e['box'] = json.loads(e['box'])
        calls = [c for r in state.calls for c in r.get('calls', [])]
        data = dict(tracks=tracks, arrival=arrival_statistics(tracks), entities=entities, alerts=state.alerts, gpu_calls=len(calls), gpu_requests=len(state.calls), gpu_seconds=sum((r.get('gpu_seconds', 0) for r in state.calls)), qa=state.qa, hint_records=list(state.hints.records_view()), classifications=state.classifications, notes=['draft truth', 'HUD measured on native renderer acknowledgment at server receipt', 'GPU generation cannot be interrupted; priority applies at next dispatch'], events=events)
        (state.folder / 'evaluation-export.json').write_text(json.dumps(data, ensure_ascii=False, indent=2))
        (state.folder / 'ocr-cache.json').write_text(json.dumps(state.ocr_cache, ensure_ascii=False))
        (state.folder / 'ground-cache.json').write_text(json.dumps(state.ground_cache, ensure_ascii=False))

def snapshot(state: Context):
    with state.lock:
        from assistant.display.bridge import refresh_alert
        if getattr(state,'pose_service',None):state.pose_service.expire()
        if state.state.get('mode','vision')=='vision':refresh_alert(state)
        return dict(state.state, dropped=state.mailbox.dropped, buffered_frames=state.mailbox.pending_count(), verification_queue=len(state.scheduler.pending), scanner_done=state.scanner_done, playback_scale=state.playback_scale, intents=state.memory.rows('SELECT * FROM intents'), observations=len(state.entity_table), tracks=len(state.entity_table), **state.hud(state.state.get('source_ts', 0)))
