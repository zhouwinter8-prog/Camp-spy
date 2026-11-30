"""Execute model actions after grounding. Confirmation is tied to a stored snapshot."""
from assistant.agent import cards, mutations, recall, storage
from assistant.agent.policy import guard

TASK_ACTIONS = {'add_task', 'remove_task', 'replace_task', 'set_focus', 'complete_task'}


def result(reply, evidence=None, options=None, status='完成'):
    return dict(reply=cards.pages(reply)[0], pages=cards.pages(reply), page_seconds=2, evidence=evidence or [], options=options or [], status=status)


def request_confirmation(agent, candidate):
    actions = candidate['actions']
    for item in actions:
        if item['action'] == 'clear_all':
            item['task_ids'] = [task['id'] for task in agent.tasks()]
    storage.put(agent.m, 'pending', dict(type='confirm', actions=actions, reply=candidate['reply']))
    labels = []
    for item in actions:
        if item['action'] == 'clear_all': labels.append('清空全部任务')
        elif item['action'] == 'forget':
            labels.append('删除 '+item['target']+' 记录' if item['scope']=='memory' and item.get('target') else '删除观测记录' if item['scope']=='memory' else '删除'+item.get('target','记录'))
        else: labels.append(candidate['reply'].rstrip('？?'))
    return result('、'.join(dict.fromkeys(labels))+'？', options=['确认', '取消'], status='待确认')


def confirmation(agent):
    pending = storage.get(agent.m, 'pending')
    if not pending or pending['type'] != 'confirm':
        return result('没有待确认操作')
    evidence = []
    changed = []
    for item in pending['actions']:
        if item['action'] == 'clear_all':
            for task_id in item['task_ids']:
                agent.m.cancel(task_id)
        else:
            output, task_id = apply_action(agent, item, pending.get('reply', '已确认'))
            evidence.extend(output['evidence'])
            if task_id is not None:
                changed.append(task_id)
    if changed:
        storage.put(agent.m, 'last', changed)
    storage.put(agent.m, 'pending', None)
    return result('已执行确认的操作', evidence=evidence)


def clarification(agent, candidate):
    pending = storage.get(agent.m, 'pending')
    options = candidate['actions'][0]['options']
    if not pending or pending['type'] != 'confirm':
        storage.put(agent.m, 'pending', dict(type='clarify', options=options,
                                            resume=candidate.get('resume')))
    return result('请选择目标', options=options, status='待确认')


def apply_action(agent, item, reply):
    name = item['action']
    if name in TASK_ACTIONS:
        task_id = mutations.mutate_task(agent, item)
        return result(cards.mutation(item)), task_id
    if name == 'set_profile':
        agent.m.set_profile(item['key'], item['value'])
        storage.put(agent.m, 'last_profile', item['key'])
        storage.put(agent.m, 'suggest:' + item['key'], item.get('suggest_target', item['value']))
    if name == 'forget':
        mutations.forget(agent, item)
    if name == 'query_memory':
        card, evidence = recall.retrieve(agent, item)
        return result(cards.query(item,evidence), evidence=evidence), None
    return result(cards.mutation(item)), None


def execute(agent, candidate):
    checked = guard(agent, candidate)
    names = [item['action'] for item in checked['actions']]
    if names == ['confirm']:
        return confirmation(agent), checked
    if names == ['cancel']:
        storage.put(agent.m, 'pending', None)
        return result('已取消本次操作'), checked
    if names == ['clarify']:
        return clarification(agent, checked), checked
    if checked['needs_confirm']:
        return request_confirmation(agent, checked), checked
    changed = []
    evidence = []
    outputs=[]
    for item in checked['actions']:
        output, task_id = apply_action(agent, item, checked['reply'])
        outputs.append(output)
        evidence.extend(output['evidence'])
        if task_id is not None:
            changed.append(task_id)
    if changed:
        storage.put(agent.m, 'last', changed)
    storage.put(agent.m, 'pending', None)
    output=result(' · '.join(''.join(o['pages']) for o in outputs), evidence=evidence)
    return output, checked
