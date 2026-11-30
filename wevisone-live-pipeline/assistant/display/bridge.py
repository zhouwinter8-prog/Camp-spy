from assistant.contracts import BackendPort, MemoryPort, DecisionPort, TrackerPort, QueuePort, Track, Evidence, Reminder, Frame
"""Layer service. Context declares the canonical stores and callbacks it consumes."""
import time
from assistant.display.hud import overlay_state
from assistant.config import CONFIG
from typing import Any, Protocol

class Context(Protocol):
    alerts: list[Reminder]
    entity_table: dict[str, Track]
    export: Any
    feed_epoch: float | None
    hints: DecisionPort
    memory: MemoryPort
    playback_scale: float
    precise_results: dict[str, Evidence]
    state: dict

def refresh_alert(state: Context, now=None):
    """Advance presentation without fabricating a native display receipt."""
    now=time.time() if now is None else now
    generation=getattr(state,'mode_generation',0)
    current=state.state.get('alert')
    if current and current.get('mode_generation',0)!=generation:current=None
    pending=[a for a in state.alerts if a.get('mode_generation',0)==generation and not any(k in a for k in ('hud_source_ts','superseded_at','expired_at'))]
    if current in pending and len(pending)>1 and now-current.get('offered_at',now)>=CONFIG['decision']['alert_dwell_s']:
        current['expired_at']=now
        pending.remove(current)
        state.memory.event('alert_rotation',dict(alert_id=current['alert_id'],at=now))
    chosen=next(iter(pending),current)
    if chosen:
        chosen.setdefault('offered_at',now)
    state.state['alert']=chosen

def displayed(state: Context, payload):
    at = time.time()
    state.memory.event('display_ack', dict(payload, received_at=at))
    for alert in state.alerts:
        if alert.get('alert_id') == payload.get('alert_id') and 'hud_source_ts' not in alert:
            alert['hud_wall_s'] = at - state.feed_epoch if state.feed_epoch else None
            alert['hud_source_ts'] = payload.get('source_ts',state.state.get('source_ts'))
            alert['displayed_at'] = at
    refresh_alert(state,at)
    state.export()

def hud(state: Context, source_ts):
    return overlay_state(state.entity_table, state.precise_results, state.hints.records_view(), state.memory.rows('SELECT * FROM intents'), source_ts, decision_source_ts=state.state.get('source_ts',source_ts))

def emit_alert(state: Context, payload):
    payload['mode_generation']=getattr(state,'mode_generation',0)
    if hasattr(state, 'agent') and payload.get('stage') in ['hint', 'confirm']:
        with state.memory.lock:
            cur = state.memory.db.execute('INSERT OR IGNORE INTO agent_notifications VALUES(?,?,?,?)', (payload.get('intent'), payload.get('canonical_name', ''), payload.get('category', ''), payload['stage']))
            state.memory.db.commit()
            if not cur.rowcount:
                return
    state.alerts.append(payload)
    state.memory.event('two_stage_alert', payload)
    # Confirmation supersedes its own provisional hint, including when no
    # native client is attached (recording/export uses the same state route).
    if payload.get('stage') in ('confirm','retract') and payload.get('hint_key'):
        for old in state.alerts[:-1]:
            if old.get('hint_key')==payload['hint_key'] and old.get('stage')=='hint':
                old['superseded_at']=payload['created']
    refresh_alert(state)
