from assistant.contracts import BackendPort, MemoryPort, DecisionPort, TrackerPort, QueuePort, Track, Evidence, Reminder, Frame
from assistant.config import CONFIG
'Layer service. Context declares the canonical stores and callbacks it consumes.'
import time
from typing import Any, Protocol

class Context(Protocol):
    active: bool
    entity_table: dict[str, Track]
    lazy: Any
    lock: Any
    memory: MemoryPort
    scheduler: QueuePort
    state: dict

def lazy(state: Context, candidates):
    with state.lock:
        for row in candidates:
            track = state.entity_table.get(row['track_id'])
            if track:
                state.scheduler.offer(track, time.time(), 1.0)
    deadline = min(state.state['deadline'], time.time() + CONFIG['decision']['lazy_wait_s'])
    ids = {r['track_id'] for r in candidates}
    while state.active and time.time() < deadline:
        with state.lock:
            if not ids.intersection(set(state.scheduler.pending) | set(state.scheduler.inflight)):
                break
        time.sleep(0.05)
