"""Live all-frame perception -> first-readable track jobs -> causal memory -> HUD."""
from assistant.perception.stream import consume
from assistant.input.buffer import FrameBuffer
import assistant.memory.export as export_service
import assistant.intents.commands as commands_service
import assistant.display.bridge as bridge_service
import assistant.understanding.worker as worker_service
import assistant.decision.evidence as evidence_service
import assistant.scheduling.dispatch as dispatch_service
import assistant.perception.observation as observation_service
import assistant.input.ingress as ingress_service
from assistant.config import CONFIG
import threading
import uuid
import time
from pathlib import Path
from assistant.perception.tracking import Tracker
from assistant.scheduling.queue import TrackScheduler
from assistant.decision.rules import TwoStage
from assistant.decision.ground_votes import GroundVotes
from assistant.memory.store import UnifiedMemory
from assistant.intents.realtime_policy import IconBudget
from assistant.perception.board_icon import BoardPolicy

class Pipeline:

    def __init__(self, folder, seconds=300, backend=None, backend_factory=None, category_memory_path=None, session_id=None):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / 'frames').mkdir(exist_ok=True)
        (self.folder / 'crops').mkdir(exist_ok=True)
        (self.folder / 'originals').mkdir(exist_ok=True)
        self.memory = UnifiedMemory(self.folder / 'memory.sqlite', session_id or self.folder.name)
        from assistant.memory.categories import CategoryMemory
        self.category_memory = CategoryMemory(category_memory_path or self.folder / 'category-memory.sqlite')
        self.lock = threading.RLock()
        self.mailbox = FrameBuffer()
        self.backend = backend
        self.backend_factory = backend_factory
        self.tracker = Tracker(max_gap=CONFIG['perception']['track_max_gap_s'], event=self.memory.event)
        self.scheduler = TrackScheduler(event=self.memory.event, estimate={int(k): v for k, v in CONFIG['scheduler']['initial_cost_s'].items()})
        from assistant.agent.core import Agent
        from assistant.scheduling.dialogue import DialogueQueue
        self.dialogue_queue = DialogueQueue()
        self.active = True
        self.scanner_done = False
        self.frame_id = 0
        self.preview = b''
        self.feed_epoch = None
        self.latest = None
        self.fast_runs = 0
        self.fast_pending = {}
        self.precise_results = {}
        self.classifications = []
        self.classified_texts = {}
        self.hints = TwoStage(self.memory.event, self.emit_alert)
        self.blind_icons = CONFIG['icons']['blind_enabled']
        self.board_policy = BoardPolicy(self.tracker.max_gap)
        self.track_categories = {}
        self.ground_pending = []
        self.ground_votes = GroundVotes()
        self.ground_inflight = False
        self.last_board_ground_frame = None
        self.icon_budget = IconBudget()
        self.scene_previous = None
        self.memory_pending = {}
        self.expired_keys = set()
        self.playback_scale = CONFIG['input']['slowdown']
        self.last_ground = -1000000.0
        self.calls = []
        self.alerts = []
        self.qa = []
        self.ocr_cache = []
        self.ground_cache = []
        self.state = dict(status='waiting', description='等待视频输入', latest_frame=0, processed=0, failed=0, alert=None, reply='', result=None, backend='Modal / Qwen3-VL-4B-Instruct BF16 / A10G', backend_ready=False, started=time.time(), deadline=time.time() + seconds, scanned=0)
        self.mode_generation = 0
        from assistant.vision_requests import VisionRequests
        self.vision_requests = VisionRequests(context=lambda: (self.mode_generation, getattr(getattr(self,'pose_service',None),'revision',None)))
        self.state.update(bridge_session=uuid.uuid4().hex, mode='vision', input_source='live', visual_inflight=0, voice=dict(state='idle',text='',error=None))
        self.agent = Agent(self.memory, self._dialogue, self.state)
        self.state['agent']['mode'] = 'vision'
        from assistant.companion import from_environment
        from_environment(self)

    def set_mode(self, mode):
        from assistant.input.modes import set_mode
        return set_mode(self, mode)

    @property
    def entity_table(self):
        """The one canonical track/entity table, shared by explicit layer contexts."""
        return self.tracker.tracks

    def submit(self, jpeg, source_ts, pose_revision=None):
        return ingress_service.submit(self, jpeg, source_ts,pose_revision=pose_revision)

    def work(self):
        try:
            if self.backend is None:
                self.backend = self.backend_factory(self.folder)
            self.state.update(backend_ready=True, backend_ready_at=time.time(), status='watching')
            self.memory.event('backend_ready', self.state.copy())
            verifier = threading.Thread(target=self.verify, daemon=True)
            verifier.start()
            consume(self)
            self.scanner_done = True
            verifier.join(timeout=max(1, self.state['deadline'] - time.time()))
            self.tracker.finish()
            for track in self.tracker.export():
                self.memory.save_track(track)
            self.hints.expire(final=True)
            self.memory.create_episode()
        except Exception as exc:
            self.state.update(status='error', error=str(exc) or type(exc).__name__)
            self.memory.event('pipeline_error', dict(error=str(exc)))
        finally:
            self.scanner_done = True
            if self.backend:
                self.backend.close()
            self.active = False
            self.vision_requests.close()
            self.mailbox.close()
            if self.state['status'] != 'error':
                self.state['status'] = 'stopped'
            self.memory.event('session_stop', self.snapshot())
            self.export()

    def emit_alert(self, payload):
        return bridge_service.emit_alert(self, payload)

    def has_board_candidates(self, source_ts=None):
        return observation_service.has_board_candidates(self, source_ts)

    def _queue_ground(self, frame, now, reason):
        return observation_service._queue_ground(self, frame, now, reason)

    def observe(self, frame, texts=(), objects=()):
        return observation_service.observe(self, frame, texts, objects)

    def select_work(self, now):
        return dispatch_service.select_work(self, now)

    def accept_board_icon(self, result, item, channel, now):
        return evidence_service.accept_board_icon(self, result, item, channel, now)

    def verify(self):
        return worker_service.verify(self)

    def displayed(self, payload):
        return bridge_service.displayed(self, payload)

    def snapshot(self):
        return export_service.snapshot(self)

    def hud(self, source_ts):
        result = bridge_service.hud(self, source_ts)
        if self.state['mode'] != 'vision':
            result['highlights'] = []
        return result

    def _dialogue(self, payload):
        if not self.state.get("backend_ready") or not getattr(self, "verifier_running", False):
            raise RuntimeError("dialogue backend not ready")
        return self.dialogue_queue.submit(payload)

    def command(self, text, source="text", expected_request=None):
        if getattr(self,'pose_only',False) and not getattr(self,'companion',None):
            raise ValueError('pose-only chat requires a companion service')
        if getattr(self,'companion_only',False):
            return self.companion_chat(text,source,expected_request)
        from assistant.agent import storage
        with self.lock, self.memory.lock:
            if source == 'voice' and self.state['mode'] == 'off':
                raise ValueError('voice disabled in off mode')
            if expected_request is not None and expected_request != storage.get(self.memory, 'request_id', 0):
                raise ValueError('request superseded')
            request_id, context = self.agent.start_request(text, source)
        candidate, raw, error = self.agent.understand(context)
        reply = self.agent.finish_request(request_id, source, candidate, raw, error)
        if getattr(self, 'companion', None) and reply != '旧请求已作废':
            from assistant.companion import respond
            with self.lock, self.memory.lock:
                execution = dict(reply=reply, status=self.state['agent']['status'], error=bool(error))
            chat_only = not error and all(item['action'] in {'none','query_memory','set_profile'} and not item.get('result') for item in candidate['actions'])
            reply = respond(self,text,request_id,execution,chat_only=chat_only)
        return reply

    def companion_chat(self,text,source='text',expected_request=None):
        from assistant.agent import storage, executor
        from assistant.companion import respond
        if not getattr(self,'companion',None): raise ValueError('companion is disabled')
        with self.lock, self.memory.lock:
            if source=='voice' and self.state['mode']=='off': raise ValueError('voice disabled in off mode')
            if expected_request is not None and expected_request!=storage.get(self.memory,'request_id',0):
                raise ValueError('request superseded')
            request_id,_=self.agent.start_request(text,source)
            # A direct conversation cannot confirm, cancel or overwrite a pending task choice.
            pending=storage.get(self.memory,'pending')
            options=(['确认','取消'] if pending.get('type')=='confirm' else pending.get('options',[])) if pending else []
            output=executor.result('请先处理待确认任务' if pending else '正在陪你',
                                   options=options,status='待确认' if pending else '完成')
            self.agent.view(request_id,source,output)
        return respond(self,text,request_id,dict(reply='本轮仅陪伴对话，未执行或确认任何任务',status='仅对话',error=False),chat_only=not pending)

    def lazy(self, candidates):
        if self.state['mode'] != 'vision':
            return None
        return commands_service.lazy(self, candidates)

    def export(self):
        return export_service.export(self)

    def stop(self):
        self.vision_requests.close()
        self.active = False
        self.mailbox.close()
        if getattr(self,'pose_service',None):self.pose_service.close()
        from assistant.companion import schedule_sync
        schedule_sync(self)
