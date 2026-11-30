"""Model-first personal agent. The only language rules live in failure-only fallback."""
import json
import time

from assistant.agent import executor, recall, storage
from assistant.agent.brain import validate
from assistant.agent.fallback import action as act, fallback, plan
from assistant.agent.mutations import add as add_task
from assistant.agent.targets import TAXONOMY, rule_for, task_matches
from assistant.config import CONFIG
from assistant.intents.matching import entity_matches


class Agent:
    def __init__(self, memory, brain=None, state=None):
        self.m = memory
        self.brain = brain
        self.state = state if state is not None else {}
        storage.init(memory)
        default = dict(status='待命', reply='', options=[], source='text',
                       request_id=storage.get(memory, 'request_id', 0))
        self.state['agent'] = storage.get(memory, 'view', default)

    def tasks(self):
        return self.m.rows("SELECT * FROM intents WHERE status='pending' ORDER BY priority DESC,id")

    def matching(self, target):
        return [task for task in self.tasks() if task_matches(task, target)]

    def add(self, target):
        compiled = rule_for(target, recall.context_entities(self.m), self.tasks())
        if not compiled:
            raise ValueError('target is not grounded')
        return add_task(self, compiled, target)

    def context(self, text):
        return dict(input=text, day=recall.session_day(self.m), tasks=self.tasks(),
                    profiles=self.m.rows('SELECT * FROM profile'),
                    history=self.m.rows('SELECT role,text FROM dialogue ORDER BY id DESC LIMIT 11')[::-1][:-1],
                    pending=storage.get(self.m, 'pending'),
                    last=storage.get(self.m, 'last', []),
                    last_profile=storage.get(self.m, 'last_profile'),
                    evidence=recall.context_entities(self.m), taxonomy=TAXONOMY)

    def view(self, request_id, source, output, error=None):
        view = dict(output, request_id=request_id, source=source, mode=self.state.get('mode', 'vision'), error=error,
                    fallback=bool(error), injected=bool(CONFIG['agent']['inject_failure']))
        if error:
            view['status'] = '异常'
        self.state.update(agent=view, reply=view['reply'], reply_at=time.time())
        storage.put(self.m, 'view', view)
        return view

    def start_request(self, text, source):
        if source not in {'text', 'voice'}:
            raise ValueError('invalid source')
        if not isinstance(text, str) or not 0 < len(text) <= 500:
            raise ValueError('invalid text')
        with self.m.lock:
            request_id = storage.get(self.m, 'request_id', 0) + 1
            storage.put(self.m, 'request_id', request_id)
            storage.say(self.m, request_id, source, 'user', text)
            self.view(request_id, source, executor.result('正在理解', status='处理中'))
            context = self.context(text)
            context['request_id'] = request_id
            context['source'] = source
        return request_id, context

    def understand(self, context):
        raw = None
        try:
            if CONFIG['agent']['inject_failure']:
                raise TimeoutError('injected model timeout')
            if self.brain is None:
                raise RuntimeError('dialogue model unavailable')
            for attempt in range(2):
                response=self.brain(context)
                raw=response.get('raw',response) if isinstance(response,dict) else response
                try:
                    candidate=validate(raw, utterance=context['input'])
                    break
                except (ValueError,TypeError,KeyError) as error:
                    if attempt:raise
                    context=dict(context,validation_error=str(error),previous_output=raw)
            return candidate, raw, None
        except Exception as error:
            return fallback(context['input']), raw, type(error).__name__ + ': ' + str(error)

    def finish_request(self, request_id, source, candidate, raw, error):
        with self.m.lock:
            if request_id != storage.get(self.m, 'request_id'):
                self.m.event('agent_stale', dict(request_id=request_id))
                return '旧请求已作废'
            output, checked = executor.execute(self, candidate)
            self.view(request_id, source, output, error)
            storage.say(self.m, request_id, source, 'assistant', output['reply'], output['evidence'])
            forgotten = any(item['action'] == 'forget' for item in checked['actions'])
            self.m.event('agent_result', dict(request_id=request_id,
                         actions=[act('forget')] if forgotten else checked['actions'],
                         model_raw=None if forgotten else raw,
                         error=error, evidence=[] if forgotten else output['evidence']))
            return output['reply']

    def command(self, text, source='text'):
        request_id, context = self.start_request(text, source)
        candidate, raw, error = self.understand(context)
        return self.finish_request(request_id, source, candidate, raw, error)

    def suggest(self, entity):
        if entity.get('status') != 'verified':
            return None
        with self.m.lock:
            for profile in self.m.rows('SELECT * FROM profile'):
                target = storage.get(self.m, 'suggest:' + profile['key'], profile['value'])
                compiled = rule_for(target, [entity], self.tasks())
                if not compiled or not entity_matches(entity, compiled['rule']):
                    continue
                if any(entity_matches(entity, json.loads(task['rule']))
                       for task in self.tasks() if not task['paused']):
                    continue
                suggestion = self.record_suggestion(profile, entity)
                if suggestion:
                    return suggestion
        return None

    def record_suggestion(self, profile, entity):
        cursor = self.m.db.execute('INSERT OR IGNORE INTO agent_suggestions VALUES(?,?,?,?)',
                                  (entity['id'], profile['key'], profile['value'], time.time()))
        self.m.db.commit()
        if not cursor.rowcount:
            return None
        return dict(text='可留意这个目标', entity_id=entity['id'],
                    category=entity['category'], canonical_name=entity['canonical_name'],
                    source_ts=entity['t_last'], created=time.time(), stage='suggestion',
                    alert_id='profile:' + str(entity['id']) + ':' + profile['key'],
                    track_ids=json.loads(entity['track_ids']),
                    profile=dict(key=profile['key'], value=profile['value']))
