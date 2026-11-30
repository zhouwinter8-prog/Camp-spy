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
        bid=None;ask=False
        job = crop_job(item['track'], item['view'])
        job.update(icon_question=ask, board_id=bid)
        if bid:
            state.memory.event('board_precise_job', dict(track_id=item['track']['track_id'], board_id=bid, icon_question=ask, view=bv))
        path = state.folder / 'crops' / f"{job['track_id']}-{state.scheduler.attempts[job['track_id']]}.jpg"
        path.write_bytes(job['jpeg'])
        item['crop_path'] = str(path)
        jobs.append(job)
    return jobs
