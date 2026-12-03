"""Sensor modes and generation fences shared by ingress and inference workers."""
import time
from contextlib import contextmanager

MODES = {'off', 'voice', 'vision'}


def vision_enabled(pipeline, generation=None):
    return (pipeline.state.get('mode', 'vision') == 'vision'
            and (generation is None or generation == getattr(pipeline, 'mode_generation', 0)))


def set_mode(pipeline, mode):
    if not isinstance(mode, str) or mode not in MODES:
        raise ValueError('mode must be off, voice or vision')
    # The same mode is idempotent: do not cancel an active recording on retries.
    with pipeline.lock:
        if mode == pipeline.state['mode']:
            return pipeline.snapshot()
        previous = pipeline.state['mode']
        if getattr(pipeline,'vision_requests',None): pipeline.vision_requests.cancel()
        pipeline.mode_generation += 1
        pipeline.state['mode'] = mode
        pipeline.state['agent'] = dict(pipeline.state['agent'], mode=mode)
        pipeline.preview = b''
        pipeline.latest = None
        pipeline.scene_previous = None
        pipeline.mailbox.clear()
        pipeline.fast_pending.clear()
        pipeline.classified_texts.clear()
        pipeline.scheduler.attempts.clear()
        pipeline.scheduler.completed.clear()
        pipeline.scheduler.pending.clear()
        pipeline.scheduler.inflight.clear()
        pipeline.memory_pending.clear()
        pipeline.ground_pending.clear()
        pipeline.state['alert'] = None
        if getattr(pipeline,'pose_service',None):pipeline.pose_service.reset()
        # Pending visual hints are cancelled silently; remembered tasks remain.
        for record in pipeline.hints.records.values():
            if record['outcome'] == 'pending':
                record.update(outcome='cancelled', resolved_at=time.time())
        from assistant.agent import storage
        with pipeline.memory.lock:
            view = pipeline.state['agent']
            if view.get('source') == 'voice' and view.get('status') == '处理中':
                storage.put(pipeline.memory, 'request_id', storage.get(pipeline.memory, 'request_id', 0)+1)
                pipeline.state['agent'] = dict(view, mode=mode, status='待命', reply='', options=[])
        pipeline.memory.event('mode_changed', dict(previous=previous, mode=mode,
                              generation=pipeline.mode_generation))
    # Never hold pipeline.lock while acquiring the voice lock (ASR completion
    # calls command under its own lock). Invalidate active voice commands too.
    voice = getattr(pipeline, 'voice_input', None)
    if voice:
        voice.invalidate()
    return pipeline.snapshot()


@contextmanager
def visual_task(pipeline, generation):
    """Admit atomically with mode changes; already admitted RPCs may only drain."""
    with pipeline.lock:
        admitted = vision_enabled(pipeline, generation)
        if admitted:
            pipeline.state['visual_inflight'] = pipeline.state.get('visual_inflight', 0)+1
    try:
        yield admitted
    finally:
        if admitted:
            with pipeline.lock:
                pipeline.state['visual_inflight'] -= 1


def visual_call(pipeline, generation, operation):
    with visual_task(pipeline, generation) as admitted:
        if not admitted:
            return None
        try:
            return operation()
        except Exception as error:
            with pipeline.lock:
                if vision_enabled(pipeline, generation):
                    raise
                pipeline.memory.event('visual_result_discarded',
                                      dict(kind='rpc_error', generation=generation, error=type(error).__name__))
            return None
