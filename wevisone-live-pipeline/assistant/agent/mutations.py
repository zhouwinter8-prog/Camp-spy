"""Database operations after structural grounding; no language interpretation."""
import json
import time
from assistant.agent import storage


def add(agent, compiled, target):
    for task in agent.tasks():
        if task['kind'] == compiled['kind'] and json.loads(task['rule']) == compiled['rule']:
            return task['id']
    return agent.m.add_intent(compiled, '找' + target)


def mutate_task(agent, item):
    memory = agent.m
    name = item['action']
    task_id = item.get('task_id')
    if name == 'add_task':
        return add(agent, item['compiled'], item['target'])
    if name == 'remove_task':
        memory.cancel(task_id)
        return task_id
    if name == 'replace_task':
        replacement = add(agent, item['compiled'], item['new_target'])
        if replacement != task_id:
            memory.cancel(task_id)
        return replacement
    if name == 'complete_task':
        now = time.time()
        memory.db.execute("UPDATE intents SET status='fulfilled',fulfilled_at=?,updated=? WHERE id=?",
                          (now, now, task_id))
        memory.intent_version(task_id, now)
    if name == 'set_focus':
        paused = int(item.get('mode') == 'exclusive')
        memory.db.execute("UPDATE intents SET priority=0,paused=? WHERE status='pending'", (paused,))
        memory.db.execute('UPDATE intents SET priority=100,paused=0 WHERE id=?', (task_id,))
    memory.db.commit()
    return task_id


def forget_profiles(memory, item):
    removed = []
    for history_id in item['profile_ids']:
        rows = memory.rows('SELECT * FROM profile_history WHERE id=?', (history_id,))
        for row in rows:
            removed.append(row['value'])
            memory.db.execute('DELETE FROM profile WHERE key=? AND value=?', (row['key'], row['value']))
            if not memory.rows('SELECT key FROM profile WHERE key=?', (row['key'],)):
                memory.db.execute('DELETE FROM agent_state WHERE key=?', ('suggest:' + row['key'],))
            memory.db.execute('DELETE FROM profile_history WHERE id=?', (history_id,))
            memory.db.execute('DELETE FROM agent_suggestions WHERE profile_key=? AND value=?',
                              (row['key'], row['value']))
    return removed


def forget_task(memory, item):
    if 'task_ids' in item:
        return [value for task_id in item['task_ids'] for value in forget_task(memory, dict(task_id=task_id))]
    task_id = item['task_id']
    rows = memory.rows('SELECT * FROM intents WHERE id=?', (task_id,))
    memory.db.execute('DELETE FROM intent_history WHERE intent_id=?', (task_id,))
    memory.db.execute('DELETE FROM alerts WHERE intent_id=?', (task_id,))
    memory.db.execute('DELETE FROM agent_notifications WHERE intent=?', (task_id,))
    memory.db.execute('DELETE FROM intents WHERE id=?', (task_id,))
    return [row['request'] for row in rows]


def forget_entity(memory, item):
    entity_id = item['entity_id']
    rows = memory.rows('SELECT * FROM entities WHERE id=?', (entity_id,))
    if not rows:
        return []
    entity = rows[0]
    memory.db.execute('UPDATE intents SET entity_id=NULL WHERE entity_id=?', (entity_id,))
    for table in ['entity_versions', 'understandings', 'alerts', 'agent_suggestions']:
        memory.db.execute('DELETE FROM ' + table + ' WHERE entity_id=?', (entity_id,))
    for track_id in json.loads(entity['track_ids']):
        for table in ['understandings', 'track_views', 'tracks']:
            memory.db.execute('DELETE FROM ' + table + ' WHERE session=? AND track_id=?',
                              (entity['session'], track_id))
    redact_history(memory, entity_id)
    memory.db.execute('DELETE FROM episodes WHERE session=?', (entity['session'],))
    memory.db.execute('DELETE FROM entities WHERE id=?', (entity_id,))
    storage.put(memory, 'referent', None)
    return [entity['canonical_name'], entity['screenshot']] + json.loads(entity['track_ids'])


def redact_history(memory, entity_id):
    for row in memory.rows('SELECT id,payload FROM intent_history'):
        payload = json.loads(row['payload'])
        if payload.get('entity_id') == entity_id:
            payload['entity_id'] = None
            memory.db.execute('UPDATE intent_history SET payload=? WHERE id=?',
                              (json.dumps(payload, ensure_ascii=False), row['id']))


def forget(agent, item):
    handlers = dict(profile=forget_profiles, task=forget_task, memory=forget_entity)
    if item['scope']=='memory' and 'entity_ids' in item:
        removed = []
        for entity_id in item['entity_ids']:
            removed.extend(forget_entity(agent.m, dict(item, entity_id=entity_id)))
    else:
        removed = handlers[item['scope']](agent.m, item)
    for value in set(removed + [item.get('target', '')]):
        if not value:
            continue
        agent.m.db.execute('DELETE FROM dialogue WHERE instr(text,?)>0 OR instr(evidence,?)>0',
                           (value, value))
        agent.m.db.execute('DELETE FROM events WHERE instr(payload,?)>0', (value,))
    for key in ['last', 'pending', 'last_profile']:
        storage.put(agent.m, key, None)
    agent.m.db.commit()
