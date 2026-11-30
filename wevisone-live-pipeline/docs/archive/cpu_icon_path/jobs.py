from assistant.contracts import BackendPort, MemoryPort, DecisionPort, TrackerPort, QueuePort, Track, Evidence, Reminder, Frame
from assistant.perception.crops import crop_job
from assistant.perception.board_icon import icon_categories
from typing import Any, Protocol
from typing import Protocol, Any

class Context(Protocol):
    board_policy: Any
    entity_table: dict[str, Track]
    folder: Any
    lock: Any
    memory: MemoryPort
    scheduler: QueuePort
    track_categories: Any

def prepare_jobs(state: Context, batch, channel):
    jobs = []
    for item in batch:
        with state.lock:
            current = state.entity_table[item['track']['track_id']]
            enabled = channel == 'realtime' and bool(icon_categories(state.memory.pending()))
            bv, bid, ask = state.board_policy.prepare(current, item['view'], state.entity_table, state.track_categories.get(current.get('entity_id', current['track_id'])), enabled)
            if bid:
                item['view'] = bv
                current['board_id'] = bid
                for v in current['views']:
                    if v['frame_id'] == bv['frame_id']:
                        v['board_box'] = bv['box']
            if ask:
                state.board_policy.commit(bid, bv)
        job = crop_job(item['track'], item['view'])
        job.update(icon_question=ask, board_id=bid)
        if ask:
            from assistant.perception.icon_split import job_geometry
            job.update(job_geometry(job, item['view'], state.entity_table))
        if bid:
            state.memory.event('board_precise_job', dict(track_id=item['track']['track_id'], board_id=bid, icon_question=ask, view=bv))
        path = state.folder / 'crops' / f"{job['track_id']}-{state.scheduler.attempts[job['track_id']]}.jpg"
        path.write_bytes(job['jpeg'])
        item['crop_path'] = str(path)
        jobs.append(job)
    return jobs
