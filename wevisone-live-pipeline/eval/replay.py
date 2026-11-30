"""Record/replay real method transitions with cached evidence and original clocks."""
import copy
import contextvars
import importlib
import pickle
import threading
import time as real_time
from pathlib import Path
STACK = contextvars.ContextVar('clock_tapes', default=())

class Clock:

    def time(self):
        v = real_time.time()
        for tape in STACK.get():
            tape.append(v)
        return v

    def __getattr__(self, k):
        return getattr(real_time, k)

class ReplayClock:

    def __init__(self, values):
        self.values = iter(values)
        self.n = 0

    def time(self):
        self.n += 1
        return next(self.values)

    def __getattr__(self, k):
        return getattr(real_time, k)
FIELDS = ['active', 'scanner_done', 'feed_epoch', 'state', 'ground_pending', 'memory_pending', 'expired_keys', 'fast_pending', 'classified_texts', 'precise_results', 'classifications', 'playback_scale', 'alerts', 'track_categories', 'blind_icons', 'last_ground']
COMPONENTS = ['tracker', 'scheduler', 'hints', 'icon_budget', 'board_policy']

def attrs(obj):
    return copy.deepcopy({k: v for k, v in vars(obj).items() if k not in ('event', 'emit')})

def snapshot(obj, kind):
    if kind != 'pipeline':
        return attrs(obj)
    return dict(values={k: copy.deepcopy(getattr(obj, k)) for k in FIELDS}, calls=[{'gpu_seconds': c.get('gpu_seconds', 0.0)} for c in obj.calls], components={k: attrs(getattr(obj, k)) for k in COMPONENTS}, pending=copy.deepcopy(obj.memory.pending()))

def install(folder):
    import assistant.pipeline as track_pipeline
    import assistant.perception.tracking as tracking
    import assistant.decision.rules as two_stage
    import assistant.scheduling.queue as scheduling
    records = []
    lock = threading.RLock()
    path = Path(folder) / 'replay-tape.pkl'
    for mod in (track_pipeline, tracking, two_stage, scheduling):
        mod.time = Clock()

    def wrap(cls, name, kind):
        original = getattr(cls, name)

        def wrapped(self, *args, **kwargs):
            before = snapshot(self, kind)
            times = []
            token = STACK.set(STACK.get() + (times,))
            events = []
            if kind == 'decision':
                emit = self.emit

                def recording(payload):
                    events.append(copy.deepcopy(payload))
                    return emit(payload)
                self.emit = recording
            try:
                result = original(self, *args, **kwargs)
            finally:
                STACK.reset(token)
                if kind == 'decision':
                    self.emit = emit
            after = snapshot(self, kind)
            if kind == 'pipeline' and (not any(result[:3])) and (not result[3]) and (before['components']['hints']['records'] == self.hints.records):
                return result
            if kind == 'decision' and before == after and (not events):
                return result
            with lock:
                records.append(dict(kind=kind, method=name, before=before, args=copy.deepcopy(args), kwargs=copy.deepcopy(kwargs), times=times, result=copy.deepcopy(result), after=after, alerts=events))
            return result
        setattr(cls, name, wrapped)
    original_export = track_pipeline.Pipeline.export

    def export(self):
        result = original_export(self)
        if not self.active:
            with lock:
                with path.open('wb') as f:
                    pickle.dump(records, f)
        return result
    track_pipeline.Pipeline.export = export
    wrap(track_pipeline.Pipeline, 'select_work', 'pipeline')
    wrap(tracking.Tracker, 'update', 'tracking')
    for name in ('hint', 'resolve', 'expire'):
        wrap(two_stage.TwoStage, name, 'decision')

class FakeMemory:

    def __init__(self, intents):
        self.intents = intents

    def pending(self):
        return self.intents

    def event(self, *a):
        pass

class PortableUnpickler(pickle.Unpickler):

    def find_class(self, module, name):
        mapping = {'scheduling': 'assistant.scheduling.queue', 'realtime_policy': 'assistant.intents.realtime_policy'}
        try:
            return super().find_class(module, name)
        except ModuleNotFoundError:
            return super().find_class(mapping.get(module, module), name)

def canonical(v):
    if hasattr(v, '__dataclass_fields__'):
        return {k: canonical(a) for k, a in vars(v).items()}
    if isinstance(v, dict):
        return {k: canonical(a) for k, a in v.items()}
    if isinstance(v, (tuple, list)):
        return [canonical(a) for a in v]
    return v

def verify(folder, modules=None):
    modules = modules or dict(pipeline='assistant.pipeline', tracking='assistant.perception.tracking', decision='assistant.decision.rules', scheduler='assistant.scheduling.queue', policy='assistant.intents.realtime_policy', board='assistant.perception.board_icon')
    mods = {k: importlib.import_module(v) for k, v in modules.items()}
    mods.update({name: importlib.import_module('assistant.' + name) for name in ['scheduling.dispatch', 'perception.observation', 'understanding.worker', 'decision.evidence']})
    records = PortableUnpickler((Path(folder) / 'replay-tape.pkl').open('rb')).load()
    counts = {}
    failures = []
    for index, r in enumerate(records):
        kind = r['kind']
        events = []
        if kind == 'pipeline':
            obj = mods['pipeline'].Pipeline.__new__(mods['pipeline'].Pipeline)
            obj.__dict__.update(copy.deepcopy(r['before']['values']))
            obj.calls = r['before']['calls']
            obj.lock = threading.RLock()
            obj.memory = FakeMemory(r['before']['pending'])
            for key, cls in [('tracker', mods['tracking'].Tracker), ('scheduler', mods['scheduler'].TrackScheduler), ('hints', mods['decision'].TwoStage), ('icon_budget', mods['policy'].IconBudget), ('board_policy', mods['board'].BoardPolicy)]:
                c = cls.__new__(cls)
                c.__dict__.update(copy.deepcopy(r['before']['components'][key]))
                c.event = lambda *_: None
                if key == 'hints':
                    c.emit = obj.emit_alert
                setattr(obj, key, c)
        else:
            cls = mods[kind].Tracker if kind == 'tracking' else mods[kind].TwoStage
            obj = cls.__new__(cls)
            obj.__dict__.update(copy.deepcopy(r['before']))
            obj.event = lambda *_: None
            if kind == 'decision':
                obj.emit = lambda p: events.append(copy.deepcopy(p))
        clock = ReplayClock(r['times'])
        saved = {}
        for key, m in mods.items():
            if hasattr(m, 'time'):
                saved[key] = m.time
                m.time = clock
        try:
            result = getattr(obj, r['method'])(*copy.deepcopy(r['args']), **copy.deepcopy(r['kwargs']))
            if canonical(result) != canonical(r['result']) or canonical(snapshot(obj, kind)) != canonical(r['after']) or events != r['alerts'] or (clock.n != len(r['times'])):
                failures.append(dict(index=index, kind=kind, method=r['method'], reason='state/result/alerts/clock differs'))
        except Exception as exc:
            failures.append(dict(index=index, kind=kind, method=r['method'], reason=repr(exc)))
        finally:
            for key, value in saved.items():
                mods[key].time = value
        counts[kind] = counts.get(kind, 0) + 1
    return dict(transitions=len(records), counts=counts, failures=failures, passes=not failures, scope='Exact real-run tracker transitions, productive/final queue selections, changed hint/resolve/expire transitions; original method inputs, evidence state, clocks. Boundary snapshots preserve actual concurrency; not a throughput benchmark.')
if __name__ == '__main__':
    import sys
    import json
    r = verify(Path(sys.argv[1]))
    print(json.dumps(r, ensure_ascii=False, indent=2))
