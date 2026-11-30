"""Structural safety checks. This module never examines user utterance keywords."""
import copy

from assistant.agent import recall, storage
from assistant.agent.fallback import action, plan
from assistant.agent.targets import TAXONOMY, closest, normalize, rule_for, task_matches

TASK_ACTIONS = {'remove_task', 'complete_task', 'set_focus', 'replace_task'}
CONTROL_ACTIONS = {'confirm', 'cancel', 'clarify', 'clear_all', 'forget'}


def clarify(options, resume=None):
    options = list(dict.fromkeys(options))[:8]
    result = plan(action('clarify', options=options[:8]), reply='请选择目标')
    result['resume'] = resume
    return result


def task_candidates(agent, item):
    target = item.get('old_target', '') if item['action'] == 'replace_task' else item.get('target', '')
    matches = [task for task in agent.tasks() if task_matches(task, target)] if target else []
    if len(matches) != 1 and item['action'] == 'replace_task':
        last = storage.get(agent.m, 'last', []) or []
        matches = [task for task in agent.tasks() if task['id'] in last]
    if item.get('reference') and not matches:
        matches = agent.tasks()
    return matches


def ground_task(agent, item):
    matches = task_candidates(agent, item)
    if not matches and item['action'] != 'replace_task':
        return plan(action('none'), reply='没有这项挂起任务')
    if len(matches) != 1:
        return clarify([str(task['id']) + ':' + task['request'] for task in (matches or agent.tasks())], item)
    item['task_id'] = matches[0]['id']
    if item['action'] == 'replace_task':
        return ground_add(agent, item, 'new_target')
    return None


def ground_add(agent, item, field='target'):
    if item.get('reference'):
        reference = ground_memory(agent, item)
        if reference:
            return reference
        entity = agent.m.rows('SELECT * FROM entities WHERE id=?', (item['entity_id'],))[0]
        item[field] = entity['canonical_name']
    compiled = rule_for(item.get(field, ''), recall.context_entities(agent.m), agent.tasks())
    if not compiled:
        compiled=dict(kind='按名称查找',queries=[],rule=dict(categories=[],canonical_contains=item[field]))
    target_kind=item.get('target_kind',compiled['rule'].get('target_kind','name'))
    description=item.get('visual_description') or compiled['rule'].get('visual_description') or item[field]
    compiled['rule'].update(target_kind=target_kind,visual_description=description,target=item[field])
    if target_kind=='category':
        compiled['kind']=item[field] if not compiled['rule'].get('categories') else compiled['kind']
        compiled['rule']['categories']=compiled['rule'].get('categories') or [item[field]]
        compiled['rule']['canonical_contains']=None
    if target_kind in {'object','icon'}:
        compiled['queries']=[description]
        if not compiled['rule'].get('categories'):
            compiled['kind']=item[field]
            compiled['rule']['canonical_contains']=item[field]
    elif target_kind=='name':compiled['queries']=[]
    item['compiled']=compiled
    return None


def ground_memory(agent, item):
    query = dict(item, kind='observations')
    candidates = recall.observations(agent.m, query)
    if not candidates:
        return plan(action('none',result='not_seen',target=item.get('target','可靠记录')))
    if len(candidates) > 1:
        names=[entity['canonical_name'] for entity in candidates]
        return clarify(names if len(set(names))==len(names) else [str(e['id'])+':'+e['canonical_name'] for e in candidates], item)
    item['entity_id'] = candidates[0]['id']
    return None


def ground_forget(agent, item):
    if item['scope'] == 'memory':
        if item.get('selection') in {'all', 'recent'}:
            records = recall.entities(agent.m)
            if item['selection'] == 'recent':
                records = [e for e in records if e['t_last'] >= max((r['t_last'] for r in records), default=0)-30]
            if not records:
                return plan(action('none'), reply='没有可删除的记录')
            item['entity_ids'] = [e['id'] for e in records]
            return None
        return ground_memory(agent, item)
    if item['scope'] == 'task':
        matches = [task for task in agent.m.rows('SELECT * FROM intents')
                   if task_matches(task, item['target'])]
        active = [t for t in matches if t['status']=='pending']
        matches = active or matches
        if matches and len({(t['kind'],t['rule']) for t in matches}) == 1:
            item['task_ids'] = [t['id'] for t in matches]
            item['task_id'] = matches[0]['id']
            return None
        return clarify([str(task['id']) + ':' + task['request'] for task in matches], item)
    matches = [row for row in agent.m.rows('SELECT * FROM profile_history')
               if normalize(item['target']) in normalize(row['value'])
               or item['target'] == row['key']]
    if not matches:
        return plan(action('none'), reply='没有这项偏好记录')
    item['profile_ids'] = [row['id'] for row in matches]
    return None


def ground_action(agent, item):
    name = item['action']
    if name in TASK_ACTIONS:
        return ground_task(agent, item)
    if name == 'add_task':
        return ground_add(agent, item)
    if name == 'forget':
        return ground_forget(agent, item)
    if name == 'query_memory' and (item.get('reference') or
                                  item.get('target') and item.get('kind', 'observations') == 'observations'):
        return ground_memory(agent, item)
    return None


def guard(agent, candidate):
    validated=copy.deepcopy(candidate)
    analysis=validated.get('analysis',{})
    actions=validated['actions']
    pending=storage.get(agent.m,'pending')
    if actions[0]['action']=='answer_pending':
        option=actions[0]['option']
        if pending and pending['type']=='clarify' and option in pending['options']:
            resume=copy.deepcopy(pending.get('resume'))
            if resume:
                resume['target']=option.split(':',1)[-1]
                if ':' in option and option.split(':',1)[0].isdigit() and (resume['action']=='query_memory' or resume.get('scope')=='memory'):
                    resume['entity_id']=int(option.split(':',1)[0])
                actions[:]=[resume]
            else:
                return clarify(pending['options'])
        elif pending and pending['type']=='confirm':
            actions[:]=[action('confirm' if option==pending.get('options',['确认'])[0] else 'cancel')]
        else:return plan(action('none'))
    if (analysis.get('ambiguous') or analysis.get('conflict')) and not all(i['action']=='query_memory' for i in actions):
        options=analysis.get('referents',[])
        if not options:options=[t['request'] for t in agent.tasks()]
        result=clarify(options,actions[0] if actions[0]['action'] not in {'none','clarify'} else None)
        return result
    if pending and pending['type']=='confirm' and [i['action'] for i in actions]==['none']:
        return plan(action('clarify',options=['确认','取消']))
    for item in actions:
        if item['action']=='set_profile':
            compiled=rule_for(item['value'])
            item['key']='drink_wish' if compiled and compiled['kind'] in {'奶茶店','咖啡店','饮品店'} else 'health'
            if item['key']=='drink_wish' and item['value']==compiled['kind']:item['value']=item['value'].removesuffix('店')
        replacement=ground_action(agent,item)
        if replacement:return replacement
    validated['needs_confirm']=any(i['action']=='clear_all' or i['action']=='forget' and i['scope']=='memory' for i in actions)
    return validated
