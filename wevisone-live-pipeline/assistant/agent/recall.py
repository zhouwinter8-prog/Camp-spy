"""Evidence retrieval driven exclusively by structured query fields."""
import datetime
import json
import time

from assistant.agent import storage
from assistant.agent.targets import entity_matches_target, normalize
from assistant.intents.matching import entity_matches


def session_day(memory, offset=0):
    day = memory.rows('SELECT day FROM sessions WHERE id=?', (memory.session_id,))[0]['day']
    return (datetime.date.fromisoformat(day) + datetime.timedelta(days=offset)).isoformat()


def entities(memory, offset=0):
    return memory.observations_as_of(time.time(), session_day(memory, offset))


def context_entities(memory):
    return [dict(entity, day=session_day(memory, offset))
            for offset in (0, -1) for entity in entities(memory, offset)[-12:]]


def observations(memory, query):
    candidates = entities(memory, query.get('day_offset', 0))
    if 'entity_id' in query:
        return [item for item in candidates if item['id'] == query['entity_id']]
    if query.get('reference'):
        referent = storage.get(memory, 'referent')
        if referent:
            candidates = [item for item in candidates if item['id'] == referent]
    elif query.get('target'):
        candidates = [item for item in candidates
                      if (normalize(item['canonical_name']) == normalize(query['target'])
                          if query.get('target_type')=='name' else entity_matches_target(item, query['target']))]
    return candidates


def profile_evidence(memory, query):
    day = session_day(memory, query.get('day_offset', 0))
    rows = memory.rows('''SELECT h.* FROM profile_history h JOIN sessions s
                         ON h.session=s.id WHERE s.day=? ORDER BY available''', (day,))
    if query.get('key'):
        rows = [row for row in rows if row['key'] == query['key']]
    return rows


def task_outcomes(memory, query):
    day = session_day(memory, query.get('day_offset', 0))
    tasks = memory.rows('''SELECT i.* FROM intents i JOIN sessions s ON s.id=i.session
                          WHERE s.day=?''', (day,))
    sightings = observations(memory, dict(query, target='') )
    return [dict(task=task, sightings=[item for item in sightings
                                     if entity_matches(item, json.loads(task['rule']))])
            for task in tasks]


def retrieve_evidence(agent, query):
    kind = query.get('kind', 'observations')
    if kind == 'pending':
        return '待办已列出', agent.tasks()
    if kind == 'profile':
        evidence = profile_evidence(agent.m, query)
        return ('偏好记录已列出' if evidence else '没有这项记录'), evidence
    if kind == 'summary':
        evidence = observations(agent.m, dict(query, target=''))
        day = session_day(agent.m, query.get('day_offset', 0))
        completed = agent.m.rows('''SELECT i.* FROM intents i JOIN sessions s
                                   ON i.session=s.id WHERE s.day=? AND i.status='fulfilled' ''', (day,))
        summary = dict(kind='summary', day=day, observations=len(evidence),
                       completed=len(completed), pending=len(agent.tasks()))
        return '今日小结已生成', [summary] + evidence
    if kind == 'task_outcomes':
        evidence = task_outcomes(agent.m, query)
        return ('任务记录已列出' if evidence else '没有该日任务记录'), evidence
    evidence = observations(agent.m, query)
    storage.put(agent.m, 'referent', evidence[0]['id'] if len(evidence) == 1 else None)
    return ('观测记录已列出' if evidence else '没看到可靠记录'), evidence


def retrieve(agent, query):
    card, evidence = retrieve_evidence(agent, query)
    # The model call happened before the executor's memory lock. Recheck evidence here.
    if evidence and query.get('_recall_card') in [card, '记录供你参考', '已找到相关记录']:
        card = query['_recall_card']
    return card, evidence
