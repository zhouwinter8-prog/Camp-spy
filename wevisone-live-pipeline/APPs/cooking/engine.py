"""Transactional local kitchen state and a deliberately bounded Chinese grammar.

Only explicit user confirmations complete steps. Scheduling estimates reserve a
burner for each hot step; the prototype does not infer vision or cooking safety.
"""

import copy
import datetime as dt
import json
import math
import re
import sqlite3
import threading
import time
import unicodedata
import uuid

from .recipes import RECIPES, recipes_for_version


class ConflictError(ValueError):
    """The client revision or request identifier conflicts with persisted state."""


HELP = '可说：今晚两个人，七点开饭，做番茄炒蛋和紫菜蛋花汤；查看菜谱：番茄炒蛋；改成三个人；只有一个灶；完成这一步；撤销上一步；计时三分钟；取消计时；刚才做到哪了；专注模式。'
PREVIEW_STEP_MESSAGE = '正在查看菜谱预览，当前做饭任务未改变。请先说“显示总览”回到做饭，再确认或撤销当前任务的步骤。'
NUMBERS = {'零': 0, '一': 1, '两': 2, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}
NUMBER = r'[0-9零一二两三四五六七八九十]+'
# Orthographic variants only; never guess an ingredient from ASR homophones.
TRADITIONAL = str.maketrans({
    '兩': '两', '個': '个', '點': '点', '開': '开', '飯': '饭', '湯': '汤',
    '顯': '显', '專': '专', '總': '总', '覽': '览', '計': '计', '時': '时',
    '這': '这', '剛': '刚', '纔': '才', '撤': '撤', '銷': '销', '確': '确',
    '認': '认', '驟': '骤', '從': '从', '為': '为', '數': '数', '準': '准',
    '備': '备', '鍋': '锅', '竈': '灶', '爐': '炉', '換': '换',
})


def _normalize(text):
    return unicodedata.normalize('NFKC', text).translate(TRADITIONAL).strip().rstrip('。.!')


def _number(text):
    if text.isascii() and text.isdigit():
        return int(text)
    if text in NUMBERS:
        return NUMBERS[text]
    if text.count('十') == 1:
        left, right = text.split('十')
        if (not left or left in NUMBERS) and (not right or right in NUMBERS):
            return (NUMBERS[left] if left else 1) * 10 + (NUMBERS[right] if right else 0)
    raise ValueError('无法识别数字，请使用阿拉伯数字。')


def _initial():
    return dict(schema_version=1, revision=0, status='idle', layout='overview',
                message='准备今晚的一顿饭。使用本地规则和示例菜谱。',
                meal=dict(servings=2, burners=2, deadline='19:00', dishes=[]),
                steps=[], current_step=None, next_step=None, timers=[], memory=[],
                constraints=[], last_command=None, ingredients=[], schedule=None,
                confirmations=[], meal_id=0, response=None, proposal=None,
                recipe_version=2, ingredient_confirmations=[])


def _pointers(state):
    remaining = [s for s in state['steps'] if s['status'] != 'done']
    for index, step in enumerate(remaining):
        step['status'] = 'active' if index == 0 else 'pending'
    state['current_step'] = remaining[0] if remaining else None
    state['next_step'] = remaining[1] if len(remaining) > 1 else None


def _schedule(state, now):
    """List scheduling of dependencies onto burner slots and one prep surface."""
    meal = state['meal']
    scale = meal['servings'] / 2
    existing = {s['id']: s for s in state['steps']}
    steps, ingredients = [], []
    for dish_index, dish in enumerate(meal['dishes']):
        recipe = recipes_for_version(state.get('recipe_version', 1))[dish]
        for ingredient, quantity, unit in recipe['ingredients']:
            ingredients.append(dict(dish=dish, name=ingredient, quantity=round(quantity * scale, 2), unit=unit, sample=True))
        for key, title, duration, resource, dependencies in recipe['steps']:
            step_id = f'{dish_index}-{key}'
            steps.append(dict(id=step_id, dish=dish, title=title, sample=True,
                              duration_s=math.ceil(duration * (1 + (scale - 1) * 0.35)),
                              resource=resource, dependencies=[f'{dish_index}-{d}' for d in dependencies],
                              status=existing.get(step_id, {}).get('status', 'pending')))
            instruction = recipe.get('guidance', {}).get(key)
            if instruction:
                previous = existing.get(step_id, {})
                if previous.get('status') == 'done' and previous.get('guidance'):
                    steps[-1]['guidance'] = copy.deepcopy(previous['guidance'])
                else:
                    steps[-1]['guidance'] = dict(stage=key, label=instruction['label'],
                        ingredients=[dict(name=name, quantity=round(quantity * scale, 2), unit=unit)
                                     for name, quantity, unit in recipe['ingredients'] if name in instruction['ingredients']],
                        speech_hint=instruction['speech_hint'])
    ends, burner_slots, hands = {}, [0] * meal['burners'], 0
    unscheduled = list(steps)
    ordered = []
    while unscheduled:
        candidates = []
        for order, step in enumerate(unscheduled):
            if not all(d in ends for d in step['dependencies']):
                continue
            dependency_end = max((ends[d] for d in step['dependencies']), default=0)
            slot = min(range(len(burner_slots)), key=burner_slots.__getitem__)
            availability = burner_slots[slot] if step['resource'] == 'burner' else hands
            candidates.append((max(dependency_end, availability), order, slot, step))
        start, _, slot, step = min(candidates, key=lambda x: (x[0], x[1]))
        duration = 0 if step['status'] == 'done' else step['duration_s']
        end = start + duration
        step.update(scheduled_start_s=start, scheduled_end_s=end)
        if step['resource'] == 'burner':
            burner_slots[slot] = end
            step['burner_slot'] = slot + 1
        else:
            hands = end
        ends[step['id']] = end
        ordered.append(step)
        unscheduled.remove(step)
    state['steps'] = ordered
    state['ingredients'] = ingredients
    duration = max(ends.values(), default=0)
    hour, minute = map(int, meal['deadline'].split(':'))
    target = dt.datetime.fromtimestamp(now).replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()
    state['schedule'] = dict(duration_s=duration, start_at=now, finish_at=now + duration,
                             deadline_at=target, feasible=now + duration <= target,
                             latest_start_at=target - duration, sample=True)
    state['constraints'] = [f"{meal['burners']}个灶；热步骤独占灶位，备菜使用一个操作台；时间为示例估算。"]
    if now + duration > target:
        state['constraints'].append('按当前时间估算无法赶上今天的开饭时间，请调整时间或减少菜品。')
    _pointers(state)


def _parse(text):
    """Parse entire input; an unsupported trailing clause invalidates all edits."""
    exact = {
        '专注模式': 'focus', '切换专注模式': 'focus', '总览模式': 'overview', '切换总览模式': 'overview',
        '只显示当前步骤': 'focus', '只显示当前步骤和计时器': 'focus', '显示总览': 'overview',
        '完成这一步': 'complete', '这一步完成了': 'complete',
        '开始做饭': 'start', '新建一顿饭': 'new', '重新开始': 'new',
        '撤销上一步': 'undo', '撤销': 'undo', '不对,上一步没完成': 'undo', '上一步没完成': 'undo',
        '刚才做到哪了': 'recall', '做到哪了': 'recall', '回忆': 'recall',
        '取消计时': 'cancel_timer', '取消计时器': 'cancel_timer',
    }
    if text in exact:
        return exact[text], {}
    contextual = {'切好了': ['cut_pepper', 'cut_meat'], '油放好了': ['oil'],
                  '生抽放好了': ['season'], '调料放好了': ['season'], '放好了': ['oil', 'season']}
    if text in contextual:
        return 'complete', {'stages': contextual[text]}
    question = text.rstrip('？?')
    if question in ('刚才放生抽了吗', '生抽放了吗'):
        return 'ingredient_recall', {'name': '生抽'}
    if question in ('刚才放油了吗', '油放了吗'):
        return 'ingredient_recall', {'name': '食用油'}
    if question in ('放了吗', '切好了吗'):
        return 'clarify', {'message': '这是询问，还没有确认完成。请核对当前步骤，完成后明确说“完成这一步”。'}
    preview = re.fullmatch(r'查看菜谱\s*:\s*(.+)', text)
    if preview:
        dish = preview[1].strip()
        if dish not in RECIPES:
            raise ValueError('目前收录的示例菜谱：' + '、'.join(RECIPES) + '；请明确选择。')
        return 'recipe_preview', {'dish': dish}
    match = re.fullmatch(r'(?:计时|设置计时器?)(%s)(秒|分钟|分)' % NUMBER, text)
    if match:
        seconds = _number(match[1]) * (1 if match[2] == '秒' else 60)
        if not 1 <= seconds <= 86400:
            raise ValueError('计时时长应为1秒到24小时。')
        return 'timer', {'seconds': seconds}
    match = re.fullmatch(r'取消计时(?:器)?\s*(timer-\d+)', text)
    if match:
        return 'cancel_timer', {'id': match[1]}
    values = {}
    for clause in re.split('[，,；;]', text):
        clause = re.sub(r'^(?:今晚|今天|这顿饭)', '', clause.strip())
        clause = re.sub(r'^(?:改成|改为|人数改成|人数改为)', '', clause)
        match = re.fullmatch(r'(%s)(?:个人|人)' % NUMBER, clause)
        if match:
            value = _number(match[1])
            if not 1 <= value <= 12:
                raise ValueError('示例菜谱支持1到12个人。')
            key = 'servings'
        else:
            match = re.fullmatch(r'(?:只有|改成|使用)?(%s)个?(?:灶|灶台|炉灶)' % NUMBER, clause)
            if match:
                value, key = _number(match[1]), 'burners'
                if not 1 <= value <= 4:
                    raise ValueError('灶数应为1到4。')
            else:
                match = re.fullmatch(r'(?:开饭时间改成|开饭时间)?(\d{1,2}):(\d{2})(?:开饭)?', clause)
                chinese = re.fullmatch(r'(下午|晚上)?(%s)点(?:(半)|(%s)分?)?开饭' % (NUMBER, NUMBER), clause)
                if match or chinese:
                    if match:
                        hour, minute = int(match[1]), int(match[2])
                    else:
                        hour = _number(chinese[2])
                        minute = 30 if chinese[3] else (_number(chinese[4]) if chinese[4] else 0)
                        # Unqualified 1..11 denotes tonight, as documented by meal prompt.
                        if 1 <= hour <= 11:
                            hour += 12
                    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
                        raise ValueError('请提供有效的开饭时间，例如19:00开饭。')
                    key, value = 'deadline', f'{hour:02d}:{minute:02d}'
                elif clause.startswith('做'):
                    value = re.split(r'和|、|以及', clause[1:])
                    if not value or any(d not in RECIPES for d in value) or len(set(value)) != len(value):
                        raise ValueError('目前收录的示例菜谱：' + '、'.join(RECIPES) + '；请明确选择。')
                    key = 'dishes'
                else:
                    raise ValueError('未识别或存在歧义，请分成明确指令。' + HELP)
        if key in values:
            raise ValueError('同一条件出现多次，请明确一个值。')
        values[key] = value
    return 'meal', values


class KitchenStore:
    def __init__(self, db_path, clock=time.time):
        self.clock = clock
        self.lock = threading.RLock()
        self._profile_defaults = {}
        self.db = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None, timeout=10)
        self.db.execute('PRAGMA busy_timeout=10000')
        self.db.execute('CREATE TABLE IF NOT EXISTS kitchen (id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS requests (id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, response TEXT NOT NULL)')
        self.db.execute('INSERT OR IGNORE INTO kitchen VALUES (1, ?)', (json.dumps(_initial(), ensure_ascii=False),))

    def close(self):
        with self.lock:
            self.db.close()

    def _read(self):
        state = json.loads(self.db.execute('SELECT state FROM kitchen WHERE id=1').fetchone()[0])
        state.setdefault('response', None)
        state.setdefault('proposal', None)
        state.setdefault('recipe_version', 1)
        state.setdefault('ingredient_confirmations', [])
        return state

    def _write(self, state):
        self.db.execute('UPDATE kitchen SET state=? WHERE id=1', (json.dumps(state, ensure_ascii=False),))

    def _expire(self, state, now):
        expired = [t for t in state['timers'] if t['status'] == 'running' and t['deadline'] <= now]
        for timer in expired:
            timer['status'] = 'elapsed'
        if expired:
            state['proposal'] = None
            state['revision'] += 1
            state['status'] = 'confirm'
            state['message'] = '计时已到，请检查食物；尚未确认任何步骤完成。'
        return bool(expired)

    def snapshot(self):
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                state = self._read()
                if self._expire(state, self.clock()):
                    self._write(state)
                self.db.commit()
                return state
            except Exception:
                self.db.rollback()
                raise

    @staticmethod
    def _validate_request(text, source, base_revision, request_id):
        if not isinstance(text, str) or not text.strip() or len(text) > 1000:
            raise ValueError('指令应为1到1000字符的文字。')
        if not isinstance(source, str) or not source or len(source) > 80:
            raise ValueError('source必须是简短的输入来源。')
        if base_revision is not None and (type(base_revision) is not int or base_revision < 0):
            raise ValueError('base_revision必须为非负整数。')
        if request_id is not None and (not isinstance(request_id, str) or not request_id or len(request_id) > 200):
            raise ValueError('request_id必须为1到200字符。')

    def set_profile_defaults(self, values):
        """Replace verified defaults; the existing kitchen and profile DB are untouched."""
        if not isinstance(values, dict) or set(values) - {'burners', 'default_servings', 'preferred_deadline'}:
            raise ValueError('只支持灶数、默认人数和开饭时间偏好。')
        for key, upper in [('burners', 4), ('default_servings', 12)]:
            if key in values and (type(values[key]) is not int or not 1 <= values[key] <= upper):
                raise ValueError('默认人数或灶数超出范围。')
        if 'preferred_deadline' in values:
            deadline = values['preferred_deadline']
            if not isinstance(deadline, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', deadline):
                raise ValueError('默认开饭时间必须为HH:MM。')
        with self.lock:
            self._profile_defaults = copy.deepcopy(values)

    def _inherit_defaults(self, meal):
        for key, target in [('burners', 'burners'), ('default_servings', 'servings'), ('preferred_deadline', 'deadline')]:
            if key in self._profile_defaults:
                meal[target] = self._profile_defaults[key]

    def replay(self, request_id, text, source='text'):
        """Read a prior response before expensive interpretation, without changing state."""
        if request_id is None:
            return None
        self._validate_request(text, source, None, request_id)
        with self.lock:
            previous = self.db.execute('SELECT fingerprint,response FROM requests WHERE id=?', (request_id,)).fetchone()
            if previous is None:
                return None
            fingerprint = json.loads(previous[0])
            if isinstance(fingerprint, list) and len(fingerprint) == 2:
                matches = fingerprint == [text, source]
            elif (isinstance(fingerprint, list) and
                  ((len(fingerprint) == 3 and fingerprint[0] == 'command') or
                   (len(fingerprint) == 4 and fingerprint[0] in ('propose', 'apply_plan', 'clarify')))):
                matches = fingerprint[1:3] == [text, source]
            else:
                matches = False
            if not matches:
                raise ConflictError('request_id已用于另一条指令，请使用新的标识。')
            return json.loads(previous[1])

    def conversation_context(self, meal_id):
        """Read only the six latest durable turns for this meal, oldest first."""
        with self.lock:
            rows = self.db.execute(
                "SELECT response FROM requests WHERE json_extract(response, '$.meal_id')=? ORDER BY rowid DESC LIMIT 6",
                (meal_id,)).fetchall()
        context = []
        for (response,) in reversed(rows):
            state = json.loads(response)
            result = state.get('response') or {}
            proposal = state.get('proposal')
            context.append(dict(user_text=state['last_command']['text'],
                                assistant_text=state['message'],
                                status='proposed' if proposal else state['status'],
                                recipe_name=(result.get('recipe') or {}).get('name')))
        return context

    def _plan_transaction(self, method, payload, text, source, base_revision, request_id, mutate, *, preserve_response=False):
        self._validate_request(text, source, base_revision, request_id)
        fingerprint = json.dumps([method, text, source, payload], sort_keys=True, ensure_ascii=False)
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                if request_id is not None:
                    previous = self.db.execute('SELECT fingerprint,response FROM requests WHERE id=?', (request_id,)).fetchone()
                    if previous:
                        if previous[0] != fingerprint:
                            raise ConflictError('request_id已用于另一条指令，请使用新的标识。')
                        self.db.commit()
                        return json.loads(previous[1])
                state, now = self._read(), self.clock()
                self._expire(state, now)
                if base_revision is not None and base_revision != state['revision']:
                    raise ConflictError(f"版本已更新：当前{state['revision']}，请求{base_revision}。请刷新后重试。")
                candidate = copy.deepcopy(state)
                if not preserve_response:
                    candidate['response'] = None
                mutate(candidate, now)
                candidate['revision'] += 1
                candidate['last_command'] = dict(text=text, source=source, request_id=request_id, at=now)
                self._write(candidate)
                if request_id is not None:
                    self.db.execute('INSERT INTO requests VALUES (?,?,?)',
                                    (request_id, fingerprint, json.dumps(candidate, ensure_ascii=False)))
                self.db.commit()
                return copy.deepcopy(candidate)
            except Exception:
                self.db.rollback()
                raise

    def clarify(self, message, text, source='text', base_revision=None, request_id=None):
        """Publish a question without offering an empty plan for confirmation."""
        if not isinstance(message, str) or not message.strip() or len(message) > 1000:
            raise ValueError('澄清消息应为1到1000字符的文字。')

        def publish(state, now):
            state['proposal'] = None
            state['status'], state['message'] = 'confirm', message
            state['response'] = dict(kind='clarification', text=message)

        return self._plan_transaction('clarify', message, text, source, base_revision, request_id, publish)

    def propose(self, plan, text, source='text', base_revision=None, request_id=None):
        """Publish validated model actions without applying them to the meal."""
        if not isinstance(plan, dict):
            raise ValueError('方案必须为对象。')
        plan = copy.deepcopy(plan)
        if not isinstance(plan.get('summary'), str) or not plan['summary'].strip() or len(plan['summary']) > 200:
            raise ValueError('方案摘要应为1到200字符。')
        if not isinstance(plan.get('actions'), list) or len(plan['actions']) > 6:
            raise ValueError('方案最多包含6个操作。')
        if type(plan.get('profile_revision')) is not int or plan['profile_revision'] < 0:
            raise ValueError('方案需要有效的偏好版本。')
        for key in ('provider', 'model'):
            if not isinstance(plan.get(key), str) or not plan[key] or len(plan[key]) > 200:
                raise ValueError('方案需要有效的provider和model。')
        if 'id' in plan and (not isinstance(plan['id'], str) or not plan['id'] or len(plan['id']) > 200):
            raise ValueError('方案标识无效。')

        def publish(state, now):
            state['proposal'] = {key: plan[key] for key in ('summary', 'actions', 'profile_revision', 'provider', 'model')}
            state['proposal'].update(id=plan.get('id') or str(uuid.uuid4()), created_at=now,
                                     base_revision=state['revision'] + 1)
            state['status'], state['message'] = 'confirm', plan['summary']

        return self._plan_transaction('propose', plan, text, source, base_revision, request_id, publish)

    def apply_plan(self, canonical_commands, text, source='text', base_revision=None,
                   request_id=None, proposal_id=None, result_message=None):
        """Apply all bounded commands to one candidate and commit once or raise."""
        if not isinstance(canonical_commands, list) or len(canonical_commands) > 6:
            raise ValueError('方案必须为最多6条指令的列表。')
        if any(not isinstance(command, str) or not command.strip() or len(command) > 1000 for command in canonical_commands):
            raise ValueError('方案指令应为1到1000字符的文字。')
        if proposal_id is not None and (not isinstance(proposal_id, str) or not proposal_id or len(proposal_id) > 200):
            raise ValueError('方案标识无效。')
        if result_message is not None and (not isinstance(result_message, str) or len(result_message) > 1000):
            raise ValueError('结果消息必须为简短文字。')
        commands = list(canonical_commands)

        def apply(state, now):
            proposal = state.get('proposal')
            if proposal_id is not None:
                if not proposal or proposal['id'] != proposal_id or proposal['base_revision'] != state['revision']:
                    raise ConflictError('方案已过期、被替换或已处理，请刷新。')
            parsed = [_parse(_normalize(command)) for command in commands]
            if (state.get('response') or {}).get('kind') == 'recipe' and any(action in ('complete', 'undo') for action, _ in parsed):
                raise ValueError(PREVIEW_STEP_MESSAGE)
            state['proposal'] = None
            state['status'] = 'done'
            for action, values in parsed:
                self._apply(state, action, values, source, now)
            if result_message is not None:
                state['message'] = result_message
            elif not commands:
                state['message'] = '已处理方案。'
            if not commands:
                state['response'] = None

        return self._plan_transaction('apply_plan', [commands, proposal_id, result_message], text,
                                      source, base_revision, request_id, apply, preserve_response=True)

    def command(self, text, source='text', base_revision=None, request_id=None):
        self._validate_request(text, source, base_revision, request_id)
        fingerprint = json.dumps(['command', text, source], ensure_ascii=False)
        legacy_fingerprint = json.dumps([text, source], ensure_ascii=False)
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                if request_id is not None:
                    previous = self.db.execute('SELECT fingerprint,response FROM requests WHERE id=?', (request_id,)).fetchone()
                    if previous:
                        if previous[0] not in (fingerprint, legacy_fingerprint):
                            raise ConflictError('request_id已用于另一条指令，请使用新的标识。')
                        self.db.commit()
                        return json.loads(previous[1])
                state, now = self._read(), self.clock()
                if base_revision is not None and base_revision != state['revision']:
                    raise ConflictError(f"版本已更新：当前{state['revision']}，请求{base_revision}。请刷新后重试。")
                self._expire(state, now)
                state['proposal'] = None
                action = None
                try:
                    action, values = _parse(_normalize(text))
                    candidate = copy.deepcopy(state)
                    self._apply(candidate, action, values, source, now)
                    state = candidate
                except ValueError as error:
                    # Keep a blocked preview visible so repeated shortcuts stay blocked.
                    # Other errors retain the established transient-response reset.
                    if action not in ('complete', 'undo') or (state.get('response') or {}).get('kind') != 'recipe':
                        state['response'] = None
                        if action == 'complete' and 'stages' in values:
                            state['response'] = dict(kind='clarification', text=str(error))
                    state['status'], state['message'] = 'confirm', str(error)
                state['revision'] += 1
                state['last_command'] = dict(text=text, source=source, request_id=request_id, at=now)
                self._write(state)
                if request_id is not None:
                    self.db.execute('INSERT INTO requests VALUES (?,?,?)', (request_id, fingerprint, json.dumps(state, ensure_ascii=False)))
                self.db.commit()
                return copy.deepcopy(state)
            except Exception:
                self.db.rollback()
                raise

    def _remember(self, state, text, source, now):
        state['memory'].append(dict(id=f"memory-{len(state['memory']) + 1}", text=text, source=source, at=now, meal_id=state['meal_id']))

    def _apply(self, state, action, values, source, now):
        preview_response = state.get('response') if (state.get('response') or {}).get('kind') == 'recipe' else None
        if action in ('complete', 'undo') and preview_response:
            raise ValueError(PREVIEW_STEP_MESSAGE)
        state['response'] = None
        state['status'] = 'done'
        if action in ('focus', 'overview'):
            state['layout'] = action
            state['message'] = '已切换显示布局。做饭进度未改变。'
        elif action == 'recipe_preview':
            name = values['dish']
            recipe = recipes_for_version(state.get('recipe_version', 1))[name]
            servings = state['meal']['servings']
            ingredients = [dict(name=name, quantity=round(quantity * servings / 2, 2), unit=unit)
                           for name, quantity, unit in recipe['ingredients']]
            steps = [dict(title=title, duration_s=duration, resource=resource)
                     for _, title, duration, resource, _ in recipe['steps']]
            ingredient_text = '、'.join(f"{item['name']}{item['quantity']}{item['unit']}" for item in ingredients)
            step_text = '；'.join(f"{index}. {step['title']}" for index, step in enumerate(steps, 1))
            state['message'] = f'{name}（{servings}人份示例）：{ingredient_text}。做法：{step_text}。'
            state['response'] = dict(kind='recipe', text=state['message'],
                                     recipe=dict(name=name, base_servings=2, servings=servings, ingredients=ingredients, steps=steps))
        elif action == 'new':
            fresh = _initial()
            self._inherit_defaults(fresh['meal'])
            fresh.update(revision=state['revision'], layout=state['layout'],
                         memory=state['memory'], timers=state['timers'], meal_id=state['meal_id'] + 1)
            for timer in fresh['timers']:
                if timer['status'] in ('running', 'elapsed'):
                    timer['status'] = 'cancelled'
            state.update(fresh)
            state['status'] = 'done'
            state['message'] = '已新建做饭任务并取消上顿计时；请指定人数、开饭时间和示例菜谱。'
            self._remember(state, '用户新建做饭任务。', source, now)
        elif action == 'start':
            if not state['current_step']:
                raise ValueError('当前没有待做步骤。' + HELP)
            state['message'] = '开始当前步骤：' + state['current_step']['title'] + '；完成后请说“完成这一步”。'
        elif action == 'meal':
            if 'dishes' in values and state['meal']['dishes']:
                raise ValueError('已有做饭任务；请先继续当前任务。原型不支持中途替换菜品。')
            if state['meal_id'] == 0 and state['schedule'] is None:
                self._inherit_defaults(state['meal'])
            if 'dishes' in values:
                state['meal_id'] += 1
            state['meal'].update(values)
            _schedule(state, now)
            state['message'] = '已更新条件并重算示例菜谱、用量与灶位安排；步骤完成仍需确认。'
            self._remember(state, f"条件更新：{state['meal']['servings']}人，{state['meal']['burners']}个灶，{state['meal']['deadline']}开饭。", source, now)
        elif action == 'complete':
            current = state['current_step']
            if not current:
                raise ValueError('当前没有待确认的步骤；请先选择示例菜谱。')
            guidance = current.get('guidance') or {}
            if 'stages' in values and guidance.get('stage') not in values['stages']:
                raise ValueError('这句话与当前步骤不匹配，尚未推进。当前：' + current['title'] + '；请核对后明确说“完成这一步”。')
            step = next(s for s in state['steps'] if s['id'] == current['id'])
            step['status'] = 'done'
            state['confirmations'].append(step['id'])
            self._remember(state, '用户确认完成：' + step['title'], source, now)
            if guidance.get('stage') in ('oil', 'season'):
                for ingredient in guidance['ingredients']:
                    if ingredient['name'] in ('食用油', '生抽'):
                        state['ingredient_confirmations'].append(dict(step_id=step['id'], dish=step['dish'],
                            **copy.deepcopy(ingredient), source=source, at=now))
                        self._remember(state, f"用户确认加入：{step['dish']} · {ingredient['name']}{ingredient['quantity']:g}{ingredient['unit']}", source, now)
            _schedule(state, now)
            state['message'] = '已记录你的步骤确认。' + ('请继续当前步骤。' if state['current_step'] else '本次示例菜谱步骤已由你全部确认。')
        elif action == 'undo':
            if not state['confirmations']:
                raise ValueError('没有可撤销的步骤确认。')
            step_id = state['confirmations'].pop()
            state['ingredient_confirmations'] = [item for item in state['ingredient_confirmations'] if item['step_id'] != step_id]
            step = next(s for s in state['steps'] if s['id'] == step_id)
            step['status'] = 'pending'
            self._remember(state, '用户撤销完成确认：' + step['title'], source, now)
            _schedule(state, now)
            state['message'] = '已撤销上一步完成确认：' + step['title']
        elif action == 'recall':
            evidence = [m['text'] for m in state['memory'] if m.get('meal_id', 0) == state['meal_id'] and m['text'].startswith(('用户确认', '用户撤销'))]
            current = state['current_step']
            state['message'] = ('最近证据：' + evidence[-1] if evidence else '尚未记录任何步骤完成确认。') + ('；当前：' + current['title'] if current else '；当前无待执行步骤。')
            state['response'] = dict(kind='recall', text=state['message'])
        elif action == 'ingredient_recall':
            name = values['name']
            evidence = [item for item in state['ingredient_confirmations'] if item['name'] == name]
            state['message'] = ('你已确认加入：' + '；'.join(
                f"{item['dish']} · {name}{item['quantity']:g}{item['unit']}" for item in evidence)
                if evidence else f'本餐尚未记录你确认加入{name}的用量；做饭进度未改变。')
            state['response'] = preview_response or dict(kind='recall', text=state['message'])
        elif action == 'clarify':
            state['status'], state['message'] = 'confirm', values['message']
            state['response'] = preview_response or dict(kind='clarification', text=state['message'])
        elif action == 'timer':
            outstanding = [t for t in state['timers'] if t['status'] in ('running', 'elapsed')]
            if len(outstanding) >= 2:
                instructions = '或'.join('取消计时' + t['id'] for t in outstanding)
                raise ValueError('最多保留两个待处理计时器（包括已到期）；请先说“' + instructions + '”，检查食物仍需你确认。')
            seconds = values['seconds']
            timer_id = f"timer-{len(state['timers']) + 1}"
            label = state['current_step']['title'] if state['current_step'] else '厨房计时'
            state['timers'].append(dict(id=timer_id, label=label, deadline=now + seconds, status='running'))
            state['message'] = f'已启动{seconds}秒计时；到时请检查，步骤不会自动完成。'
        elif action == 'cancel_timer':
            timers = [t for t in state['timers'] if t['status'] in ('running', 'elapsed') and ('id' not in values or t['id'] == values['id'])]
            if len(timers) != 1:
                raise ValueError('请指定计时器编号，例如取消计时timer-1。' if timers else '没有可取消的计时器。')
            timers[0]['status'] = 'cancelled'
            state['message'] = '已取消计时器；做饭步骤未改变。'
