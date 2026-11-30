from assistant.contracts import BackendPort, MemoryPort, DecisionPort, TrackerPort, QueuePort, Track, Evidence, Reminder, Frame
from assistant.config import CONFIG
'Layer service. Context declares the canonical stores and callbacks it consumes.'
import io
import time
from pathlib import Path
from PIL import Image
from assistant.intents.realtime_policy import changed
from typing import Any, Protocol

class Context(Protocol):
    _queue_ground: Any
    active: bool
    feed_epoch: float | None
    folder: Any
    frame_id: Any
    icon_budget: Any
    latest: Any
    lock: Any
    mailbox: Any
    memory: MemoryPort
    playback_scale: float
    preview: Any
    scene_previous: Any
    state: dict

def submit(state: Context, jpeg, source_ts, pose_revision=None):
    from assistant.input.modes import vision_enabled
    with state.lock:
        generation = getattr(state, 'mode_generation', 0)
        if not vision_enabled(state, generation):
            raise ValueError('vision disabled in current mode')
        if pose_revision is not None and (not getattr(state,'pose_service',None) or pose_revision!=state.pose_service.revision):
            raise ValueError('pose input session changed')
    if not state.active or (state.state.get('deadline') is not None and time.time() >= state.state['deadline']):
        raise ValueError('session stopped')
    if not isinstance(source_ts, (int, float)) or not 0 <= source_ts < 864000:
        raise ValueError('invalid timestamp')
    im = Image.open(io.BytesIO(jpeg))
    if im.width * im.height > CONFIG['input']['max_image_pixels']:
        raise ValueError('image too large')
    im = im.convert('RGB')
    original = im.copy()
    im.thumbnail(tuple(CONFIG['input']['tracking_size']))
    padded = Image.new('RGB', (960, 540))
    padded.paste(im, ((960 - im.width) // 2, (540 - im.height) // 2))
    data = io.BytesIO()
    padded.save(data, 'JPEG', quality=88)
    preview = padded.copy()
    preview.thumbnail(tuple(CONFIG['input']['preview_size']))
    png = io.BytesIO()
    preview.save(png, 'PNG')
    with state.lock:
        if not vision_enabled(state, generation):
            raise ValueError('vision disabled in current mode')
        if pose_revision is not None and pose_revision!=state.pose_service.revision:
            raise ValueError('pose input session changed')
        state.frame_id += 1
        now = time.time()
        if state.feed_epoch is None:
            state.feed_epoch = now - source_ts * state.playback_scale
        frame = dict(mode_generation=generation, frame_id=state.frame_id, source_ts=float(source_ts), received=now, frame_path=str(state.folder / 'frames' / f'{state.frame_id:05d}.jpg'), jpeg=data.getvalue())
        if getattr(state,'pose_service',None):frame['pose_revision']=state.pose_service.revision
        full = original
        original_path = state.folder / 'originals' / f'{state.frame_id:05d}.jpg'
        full.save(original_path, 'JPEG', quality=94)
        frame.update(original_path=str(original_path), original_size=full.size, coordinate_size=full.size, coordinate_space='original', frame_path=str(original_path), jpeg=jpeg)
        Path(frame['frame_path']).write_bytes(frame['jpeg'])
        state.latest = frame
        state.projection_frames=(getattr(state,'projection_frames',[])+[frame])[-12:]
        state.preview = png.getvalue()
        state.state.update(latest_frame=state.frame_id, source_ts=source_ts, last_received=now)
        state.memory.event('frame_received', {k: v for k, v in frame.items() if k != 'jpeg'})
        thumbnail = padded.convert('L').resize((64, 36))
        visual_change = changed(state.scene_previous, thumbnail, state.icon_budget.config.change_threshold)
        state.scene_previous = thumbnail
        frame['visual_change']=visual_change
        if visual_change:
            state._queue_ground(frame, now, 'adjacent frame changed')
        if not getattr(state,'pose_only',False) and not state.mailbox.put(frame):
            raise ValueError('input closed')
    from assistant.perception.live_projection import schedule
    schedule(state)
    if getattr(state,'pose_service',None):state.pose_service.offer(frame)
    return frame['frame_id']
