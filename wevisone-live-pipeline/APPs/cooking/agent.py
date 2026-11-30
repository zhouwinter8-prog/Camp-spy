"""A model proposes bounded actions; local state and user confirmation execute them."""
from __future__ import annotations

import copy
import datetime as dt
import json
import re
import threading
import time
from zoneinfo import ZoneInfo

from .engine import ConflictError, PREVIEW_STEP_MESSAGE, _normalize, _parse
from .profile import KEYS, _changes
from .recipes import RECIPES, recipes_for_version

_CANCEL_MESSAGE = '已取消方案，本餐与偏好未改变。'


class InvalidPlan(ValueError):
    """A model response failed the local action contract; no actions were applied."""


def _require(condition, message):
    if not condition:
        raise InvalidPlan(message)


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def validate_plan(data, state, profile, source_text):
    """Validate the whole response and derive the preview from actual action data."""
    _require(isinstance(data, dict) and set(data) == {'summary', 'actions', 'clarification'}, '模型返回的方案格式不正确，请重试。')
    _require(isinstance(data['summary'], str) and len(data['summary']) <= 200, '方案摘要过长或无效。')
    actions = copy.deepcopy(data['actions'])
    _require(isinstance(actions, list) and len(actions) <= 6, '一次最多处理六个操作。')
    question = data['clarification']
    _require(question is None or isinstance(question, str) and 1 <= len(question.strip()) <= 300, '澄清问题无效。')
    if question:
        _require(not actions, '澄清问题不能同时执行操作。')
        return {'actions': [], 'commands': [], 'summary': question, 'clarification': question, 'read_only': True}
    _require(bool(actions), '没有可执行的安排，请补充你的要求。')
    allowed = {
        'meal.update': {'op', 'servings', 'burners', 'deadline', 'dishes'},
        'meal.new': {'op'}, 'layout.set': {'op', 'layout'}, 'timer.start': {'op', 'seconds'},
        'timer.cancel': {'op', 'timer_id'}, 'step.complete': {'op', 'step_id'}, 'step.undo': {'op'},
        'memory.recall': {'op'}, 'recipe.preview': {'op', 'dish'},
        'profile.update': {'op', 'changes'}, 'profile.forget': {'op', 'keys'},
    }
    commands, labels = [], []
    profile_ops, read_ops, completions = 0, 0, 0
    has_meal = bool(state['meal']['dishes'])
    started_new = False
    undone = False
    for action in actions:
        _require(isinstance(action, dict) and isinstance(action.get('op'), str), '模型操作不是有效对象。')
        op = action['op']
        _require(op in allowed and set(action) <= allowed[op], '模型提出了不支持的操作或字段。')
        if op in ('step.complete', 'step.undo'):
            _require((state.get('response') or {}).get('kind') != 'recipe', PREVIEW_STEP_MESSAGE)
        if op != 'meal.update':
            _require(set(action) == allowed[op], '模型操作缺少必要字段。')
        if op == 'meal.update':
            clauses = []
            if 'servings' in action:
                _require(_integer(action['servings'], 1, 12), '人数必须为1到12。')
                clauses.append(f"{action['servings']}个人")
                labels.append(f"本餐改为{action['servings']}人")
            if 'burners' in action:
                _require(_integer(action['burners'], 1, 4), '灶台数量必须为1到4。')
                clauses.append(f"只有{action['burners']}个灶")
                labels.append(f"本餐使用{action['burners']}个灶")
            if 'deadline' in action:
                value = action['deadline']
                _require(isinstance(value, str) and bool(re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', value)), '开饭时间格式无效。')
                clauses.append(value + '开饭')
                labels.append('开饭时间改为' + value)
            if 'dishes' in action:
                dishes = action['dishes']
                _require(isinstance(dishes, list) and 1 <= len(dishes) <= len(RECIPES) and
                         all(isinstance(d, str) and d in RECIPES for d in dishes) and len(set(dishes)) == len(dishes),
                         '这道菜尚未有可执行的菜谱，请先选择已支持的菜。')
                if has_meal:
                    _require(dishes == state['meal']['dishes'], '更换菜品前需要明确新建一顿饭。')
                    # Repeating existing dishes is not an attempted replacement.
                    action.pop('dishes')
                else:
                    clauses.append('做' + '和'.join(dishes))
                    labels.append('安排' + '、'.join(dishes))
                    has_meal = True
            _require(bool(clauses), '这些条件已经在当前任务中，无需重复安排。')
            commands.append('，'.join(clauses))
        elif op == 'meal.new':
            _require(not started_new, '一次只能新建一顿饭。')
            started_new, has_meal = True, False
            commands.append('新建一顿饭')
            labels.append('新建一顿饭并取消旧计时')
        elif op == 'layout.set':
            _require(action['layout'] in ('focus', 'overview'), '显示布局无效。')
            commands.append('只显示当前步骤' if action['layout'] == 'focus' else '显示总览')
            labels.append('切换为' + ('专注布局' if action['layout'] == 'focus' else '总览'))
        elif op == 'timer.start':
            _require(_integer(action['seconds'], 1, 86400), '计时时长必须在1秒到24小时之间。')
            commands.append(f"计时{action['seconds']}秒")
            labels.append(f"开始{action['seconds']}秒计时，到时检查")
        elif op == 'timer.cancel':
            _require(isinstance(action['timer_id'], str) and any(t['id'] == action['timer_id'] and t['status'] in ('running', 'elapsed') for t in state['timers']), '要取消的计时器已不存在。')
            commands.append('取消计时' + action['timer_id'])
            labels.append('取消计时器 ' + action['timer_id'])
        elif op == 'step.complete':
            completions += 1
            current = state['current_step']
            _require(completions == 1 and not started_new and not undone and current and action['step_id'] == current['id'], '只能确认当前这一步，请核对步骤。')
            _require(not re.search(r'[?？]|是否|是不是|了吗|了么', source_text), '询问是否完成不能作为步骤完成确认。')
            commands.append('这一步完成了')
            labels.append('由你确认完成：' + current['title'])
        elif op == 'step.undo':
            undone = True
            commands.append('撤销上一步'); labels.append('撤销最近一次步骤确认')
        elif op == 'memory.recall':
            read_ops += 1
            commands.append('刚才做到哪了'); labels.append('查看最近确认的步骤')
        elif op == 'recipe.preview':
            read_ops += 1
            _require(isinstance(action['dish'], str) and action['dish'] in RECIPES, '暂时没有这道菜的可执行菜谱。')
            commands.append('查看菜谱：' + action['dish']); labels.append('查看' + action['dish'] + '的菜谱')
        elif op.startswith('profile.'):
            profile_ops += 1
            if op == 'profile.update':
                _require(bool(re.search(r'记住|記住|以后|以後|长期|長期|默认|默認|保存|永久', source_text)), '请明确这是长期偏好，还是只修改这一顿饭。')
                try: _changes(action['changes'])
                except ValueError as error: raise InvalidPlan(str(error)) from None
                human = {'burners': '灶台数量', 'default_servings': '默认人数', 'disliked_ingredients': '不喜欢的食材', 'preferred_deadline': '通常开饭时间'}
                labels.extend('长期记住' + human[k] + '：' + ('、'.join(v) if isinstance(v, list) else str(v)) for k, v in action['changes'].items())
            else:
                _require(bool(re.search(r'忘|删除|刪除|移除|不再记|不再記|取消.*偏好', source_text)), '忘记偏好需要明确提出删除要求。')
                keys = action['keys']
                _require(isinstance(keys, list) and bool(keys) and all(isinstance(k, str) and k in KEYS for k in keys) and len(set(keys)) == len(keys), '要忘记的偏好字段无效。')
                labels.append('从长期偏好移除：' + '、'.join({'burners':'灶台数量','default_servings':'默认人数','disliked_ingredients':'不喜欢的食材','preferred_deadline':'通常开饭时间'}[k] for k in keys))
    _require(not profile_ops or len(actions) == 1, '请先确认长期偏好，再单独调整本餐。')
    _require(not read_ops or len(actions) == 1, '请先查看信息，再单独确认做饭操作。')
    return {'actions': actions, 'commands': commands, 'summary': '；'.join(labels)[:200],
            'clarification': None, 'read_only': bool(read_ops)}


class CookingAgent:
    def __init__(self, store, profile, interpreter, *, lock=None, overlay=None, clock=time.time):
        self.store, self.profile, self.interpreter = store, profile, interpreter
        self.lock = lock or threading.RLock()
        self.overlay = overlay or (lambda revision, status, message: None)
        self.clock = clock
        self.sequence = 0
        self.inflight = set()
        self.trace = None

    def _defaults(self):
        profile = self.profile.snapshot()
        self.store.set_profile_defaults({k: v for k, v in profile['values'].items() if k != 'disliked_ingredients'})
        return profile

    def _trace(self, state, mode, started):
        self.trace = dict(revision=state['revision'], mode=mode,
                          duration_ms=round((time.monotonic() - started) * 1000, 2),
                          **(self.interpreter.metadata if mode == 'model' and self.interpreter else {'provider':'local'}))
        return state

    def process(self, text, source='text', base_revision=None, request_id=None, proposal_id=None):
        started = time.monotonic()
        with self.lock:
            replay = self.store.replay(request_id, text, source)
            if replay is not None:
                normalized = _normalize(text)
                if proposal_id is not None and normalized in ('确认', '确认方案', '取消', '取消方案'):
                    self._validate_decision_replay(request_id, proposal_id, 'confirm' if normalized.startswith('确认') else 'cancel')
                return replay
            if request_id and request_id in self.inflight:
                raise ConflictError('同一请求仍在处理中，请稍候。')
            state = self.store.snapshot()
            revision = state['revision'] if base_revision is None else base_revision
            if revision != state['revision']: raise ConflictError('任务已变化，请刷新后重试。')
            normalized = _normalize(text)
            if normalized in ('确认', '确认方案', '取消', '取消方案'):
                proposal = state.get('proposal')
                if not proposal: return self.store.clarify('当前没有等待确认的方案。', text, source, revision, request_id)
                return self.decide(proposal_id or proposal['id'], 'confirm' if normalized.startswith('确认') else 'cancel', revision, request_id, source, text)
            self.sequence += 1
            sequence = self.sequence
            profile = self._defaults()
            try: _parse(normalized)
            except ValueError: direct = False
            else: direct = True
            if direct:
                return self._trace(self.store.command(text, source, revision, request_id), 'rules', started)
            if self.interpreter is None:
                raise RuntimeError('自然语言理解服务未连接；识别文字已保留，可以编辑后重试。')
            if request_id: self.inflight.add(request_id)
            self.overlay(revision, 'processing', '正在理解你的安排…')
            now = dt.datetime.fromtimestamp(self.clock(), ZoneInfo('America/Los_Angeles'))
            payload = {'request': text, 'meal': state['meal'], 'current_step': state['current_step'],
                       'recipe_version': state['recipe_version'],
                       'ingredient_confirmations': copy.deepcopy(state['ingredient_confirmations']),
                       'timers': [t for t in state['timers'] if t['status'] != 'cancelled'],
                       'profile': {'values': profile['values']}, 'recipes': list(RECIPES),
                       'recipe_specs': {name: dict(base_servings=2, **copy.deepcopy(recipe))
                                        for name, recipe in list(recipes_for_version(state['recipe_version']).items())[:3]},
                       'response': copy.deepcopy(state.get('response')),
                       'conversation': self.store.conversation_context(state['meal_id']),
                       'context_policy': 'conversation按时间顺序排列，仅属于当前这顿饭。status=proposed表示待确认建议，尚未执行；实际进度以meal和current_step为准。'
                                         '“刚才那道菜”等菜谱追问，优先指response中的菜谱，其次指conversation最近的recipe_name，不要擅自换成meal中的菜；指代不明就澄清。'
                                         'recipe_specs是已支持的两人份示例菜谱；response中的用量已按当前人数缩放。菜谱预览不会开始做饭。',
                       'now': {'date': now.date().isoformat(), 'time': now.strftime('%H:%M'), 'timezone':'America/Los_Angeles'}}
        try:
            response = self.interpreter.interpret(payload)
            validated = validate_plan(response, state, profile, text)
            with self.lock:
                current = self.store.snapshot()
                if self.sequence != sequence or current['revision'] != revision:
                    raise ConflictError('你已发出新的指令，较早的理解结果已作废。')
                if self.profile.snapshot()['revision'] != profile['revision']:
                    raise ConflictError('长期偏好已变化，请重新提出这次安排。')
                # Check feasibility against the same bounded engine used at confirmation.
                # This candidate is never written; a later failing action cannot publish
                # a proposal that could only fail when the user confirms it.
                candidate = copy.deepcopy(current)
                try:
                    now = self.store.clock()
                    for command in validated['commands']:
                        action, values = _parse(_normalize(command))
                        self.store._apply(candidate, action, values, source, now)
                except ValueError as error:
                    raise InvalidPlan(str(error)) from None
                if validated['clarification']:
                    result = self.store.clarify(validated['clarification'], text, source, revision, request_id)
                elif validated['read_only']:
                    result = self.store.apply_plan(validated['commands'], text, source, revision, request_id)
                else:
                    metadata = self.interpreter.metadata
                    result = self.store.propose({'summary': validated['summary'], 'actions': validated['actions'],
                        'profile_revision': profile['revision'], 'provider': metadata['provider'], 'model': metadata['model']}, text, source, revision, request_id)
                return self._trace(result, 'model', started)
        finally:
            with self.lock:
                self.inflight.discard(request_id)

    def decide(self, proposal_id, decision, base_revision, request_id, source='text', text=None):
        if decision not in ('confirm', 'cancel'): raise ValueError('请确认或取消方案。')
        text = text or ('确认方案：' if decision == 'confirm' else '取消方案：') + str(proposal_id)
        with self.lock:
            replay = self.store.replay(request_id, text, source)
            if replay is not None:
                self._validate_decision_replay(request_id, proposal_id, decision)
                return replay
            state = self.store.snapshot()
            pending = state.get('proposal')
            if state['revision'] != base_revision or not pending or pending['id'] != proposal_id:
                raise ConflictError('方案已过期、被替换或处理，请重新核对。')
            self.sequence += 1
            if decision == 'cancel':
                return self.store.apply_plan([], text, source, base_revision, request_id, proposal_id, _CANCEL_MESSAGE)
            profile = self._defaults()
            if profile['revision'] != pending['profile_revision']:
                raise ConflictError('长期偏好已变化，请重新生成方案。')
            original = state['last_command']['text']
            original_source = state['last_command']['source']
            validated = validate_plan({'summary':pending['summary'], 'actions':pending['actions'], 'clarification':None}, state, profile, original)
            action = validated['actions'][0]
            if action['op'] == 'profile.update':
                message = '已保存你确认的长期偏好，下次新建做饭任务时使用；本餐不变。'
            elif action['op'] == 'profile.forget':
                message = '已从长期偏好中移除；当前做饭任务不变。'
            else:
                return self.store.apply_plan(validated['commands'], text, source, base_revision, request_id, proposal_id)
            result = self._confirm_profile(action, original, original_source, profile['revision'],
                                           text, source, base_revision, request_id, proposal_id, message)
            self._defaults()
            return result

    def _validate_decision_replay(self, request_id, proposal_id, decision):
        # Text such as "确认" can repeat for different proposals. Bind retries to
        # the original proposal and decision, as well as the original raw input.
        with self.store.lock:
            row = self.store.db.execute('SELECT fingerprint FROM requests WHERE id=?', (request_id,)).fetchone()
            fingerprint = json.loads(row[0])
        matches = (isinstance(fingerprint, list) and len(fingerprint) == 4 and
                   fingerprint[0] == 'apply_plan' and isinstance(fingerprint[3], list) and
                   len(fingerprint[3]) == 3 and fingerprint[3][1] == proposal_id and
                   (fingerprint[3][2] == _CANCEL_MESSAGE) == (decision == 'cancel'))
        if not matches:
            raise ConflictError('request_id已用于另一个方案或决定，请使用新的标识。')

    def _confirm_profile(self, action, original, original_source, profile_revision,
                         text, source, base_revision, request_id, proposal_id, message):
        """Commit the preference, proposal acknowledgement and replay record together.

        Both stores use separate connections to one SQLite file. The coordinator
        writes the profile table on the kitchen connection so its transaction covers
        both authoritative states, including rollback on expiry, conflicts or I/O.
        """
        with self.store.lock, self.profile.lock:
            kitchen_path = self.store.db.execute('PRAGMA database_list').fetchone()[2]
            profile_path = self.profile.db.execute('PRAGMA database_list').fetchone()[2]
            if not kitchen_path or kitchen_path != profile_path:
                raise RuntimeError('长期偏好确认要求厨房任务和偏好使用同一个SQLite文件。')

            def commit(state, now):
                pending = state.get('proposal')
                if not pending or pending['id'] != proposal_id or pending['base_revision'] != state['revision']:
                    raise ConflictError('方案已过期、被替换或处理，请重新核对。')
                profile = json.loads(self.store.db.execute('SELECT state FROM kitchen_profile WHERE id=1').fetchone()[0])
                if profile['revision'] != profile_revision:
                    raise ConflictError('长期偏好已变化，请重新生成方案。')
                facts = {fact['key']: fact for fact in profile['facts']}
                confirmed_at = self.profile.clock()
                if action['op'] == 'profile.update':
                    for key, value in action['changes'].items():
                        facts[key] = dict(key=key, value=value, source_text=original,
                                          source=original_source, confirmed_at=confirmed_at)
                else:
                    for key in action['keys']:
                        facts.pop(key, None)
                ordered = [facts[key] for key in sorted(facts)]
                profile = dict(revision=profile_revision + 1, values={fact['key']: fact['value'] for fact in ordered},
                               facts=ordered, updated_at=confirmed_at)
                self.store.db.execute('UPDATE kitchen_profile SET state=? WHERE id=1', (json.dumps(profile, ensure_ascii=False),))
                state.update(proposal=None, status='done', message=message)

            return self.store._plan_transaction('apply_plan', [[], proposal_id, message], text, source,
                                                 base_revision, request_id, commit)
