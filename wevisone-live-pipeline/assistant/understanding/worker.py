from assistant.contracts import BackendPort, MemoryPort, DecisionPort, TrackerPort, QueuePort, Track, Evidence, Reminder, Frame
from assistant.perception.fallback import apply_ground
from assistant.perception.jobs import prepare_jobs
from assistant.decision.evidence import apply_coarse, apply_precise
from assistant.config import CONFIG
from assistant.agent import storage as agent_storage
'Layer service. Context declares the canonical stores and callbacks it consumes.'
import time
from typing import Any, Protocol

class Context(Protocol):
    accept_board_icon: Any
    active: bool
    backend: BackendPort
    calls: list[dict]
    lock: Any
    mailbox: Any
    memory: MemoryPort
    scheduler: QueuePort
    select_work: Any
    state: dict

def verify(state: Context):
    state.verifier_running = True
    def account_dialogue(result):
        cost = result.get("gpu_seconds", 0.0)
        state.calls.append(dict(result, task="dialogue"))
        state.scheduler.refill(time.time())
        state.scheduler.tokens -= cost
        state.scheduler.used_gpu_s += cost
        state.memory.event("gpu_dispatch", dict(kind="dialogue", priority="highest", gpu_seconds=cost))
    try:
        while state.active and time.time() < state.state['deadline']:
            if hasattr(state, 'dialogue_queue') and state.dialogue_queue.dispatch(state.backend, account_dialogue, agent_storage.get(state.memory, "request_id")):
                continue
            with state.lock:
                batch, fast, ground, done, channel = state.select_work(time.time())
                generation = getattr(state, 'mode_generation', 0)
            if batch or fast:
                from assistant.input.modes import visual_call
                def execute_batch():
                    jobs = prepare_jobs(state, batch, channel)
                    return state.backend.gpu_batch(jobs, [i['text'] for i in fast])
                result = visual_call(state, generation, execute_batch)
                if result is None:
                    continue
                now = time.time()
                state.calls.append(result)
                with state.lock:
                    from assistant.input.modes import vision_enabled
                    if not vision_enabled(state, generation):
                        for item in batch:
                            state.scheduler.inflight.pop(item['track']['track_id'], None)
                        state.scheduler.refill(now)
                        state.scheduler.tokens -= result['gpu_seconds']
                        state.scheduler.used_gpu_s += result['gpu_seconds']
                        state.memory.event('visual_result_discarded',dict(kind='gpu',generation=generation))
                        continue
                    if batch:
                        state.scheduler.complete(result['results'], result['gpu_seconds'], now)
                    else:
                        state.scheduler.refill(now)
                        state.scheduler.tokens -= result['gpu_seconds']
                        state.scheduler.used_gpu_s += result['gpu_seconds']
                    apply_coarse(state, fast, result, now, channel)
                    apply_precise(state, batch, result, now, channel)
                with state.lock:
                    if not vision_enabled(state, generation):
                        continue
                    for icon in result.get('icon_results', []):
                        item = next((i for i in batch if i['track']['track_id'] == icon['track_id']))
                        state.accept_board_icon(icon, item, channel, now)
            elif ground:
                apply_ground(state, ground)
            elif done:
                break
            else:
                time.sleep(CONFIG['scheduler']['poll_s'])
    except Exception as exc:
        state.state.update(status='error', error=str(exc), failed=state.state['failed'] + 1)
        state.memory.event('inference_error', dict(error=str(exc)))
        state.active = False
        state.mailbox.close()

    finally:
        state.verifier_running = False
