from assistant.contracts import BackendPort, MemoryPort, DecisionPort, TrackerPort, QueuePort, Track, Evidence, Reminder, Frame
from pathlib import Path
import time
from typing import Protocol, Any
from assistant.config import CONFIG

class Context(Protocol):
    active: bool
    backend: BackendPort
    lock: Any
    mailbox: Any
    memory: MemoryPort
    observe: Any
    ocr_cache: list[dict]
    state: dict
    tracker: TrackerPort

def consume(state):
    # Keep at most two RPC batches in flight. Apply strictly in source order,
    # so an early slow response cannot rewind tracking or leak across modes.
    from concurrent.futures import ThreadPoolExecutor
    from collections import deque
    pending = deque()
    with ThreadPoolExecutor(max_workers=2) as pool:
        while state.active and time.time() < state.state['deadline']:
            frame = state.mailbox.take()
            if frame is not None:
                group = [frame]
                while len(group) < CONFIG['input']['cpu_group_size'] and state.mailbox.pending_count():
                    next_frame=state.mailbox.take()
                    if next_frame is not None: group.append(next_frame)
                pending.append(pool.submit(scan_group,state,group))
            while pending and (len(pending)>=2 or pending[0].done() or state.mailbox.closed):
                apply_group(state,*pending.popleft().result())
            if frame is None and state.mailbox.closed: break
        while pending:
            apply_group(state,*pending.popleft().result())

def scan_group(state, group):
    from assistant.input.modes import vision_enabled
    with state.lock:
        generation = getattr(state, 'mode_generation', 0)
        group = [f for f in group if vision_enabled(state, f.get('mode_generation', generation))]
        if not group:
            return [], None, generation, time.time()
        seeds = []
        for t in state.tracker.export():
            if t['kind'] == 'object' and 0 <= group[-1]['source_ts'] - t['t_last'] <= state.tracker.max_gap:
                v = t['views'][-1]
                seeds.append(dict(track_id=t['track_id'], query=t.get('query'), source_ts=v['source_ts'], box=v['box'], jpeg=Path(v['frame_path']).read_bytes()))
    started = time.time()
    from assistant.input.modes import visual_call
    results = visual_call(state, generation, lambda: state.backend.scan_many(
        [Path(f['original_path']).read_bytes() if f.get('original_path') else f['jpeg'] for f in group], seeds=seeds))
    return group, results, generation, started

def process_group(state, group):
    apply_group(state,*scan_group(state,group))

def apply_group(state, group, results, generation, started):
    from assistant.input.modes import vision_enabled
    if results is None:
        return
    for f, result in zip(group, results):
        if not vision_enabled(state, generation):
            state.memory.event('visual_result_discarded', dict(kind='ocr',generation=generation))
            return
        saved = {k: v for k, v in f.items() if k != 'jpeg'}
        state.ocr_cache.append(dict(saved, result=result))
        state.memory.event('cpu_scan', dict(saved, result=result, rpc_s=(time.time() - started) / len(group)))
        with state.lock:
            if not vision_enabled(state, generation):
                return
            with state.memory.batch():
                state.observe(f, result['texts'], result.get('objects', []))
            state.state['scanned'] += 1
