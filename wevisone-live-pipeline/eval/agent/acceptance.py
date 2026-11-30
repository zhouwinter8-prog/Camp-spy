"""Load interchangeable case files, run real multi-turn inputs, preserve three scores."""
import argparse
import copy
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from assistant.agent import storage
from assistant.agent.brain import validate
from assistant.agent.core import Agent
from assistant.agent.targets import TAXONOMY, normalize, rule_for
from assistant.memory.store import UnifiedMemory

HERE = Path(__file__).parent


def load_cases(path):
    cases = json.loads(Path(path).read_text())
    if not isinstance(cases, list) or not cases:
        raise ValueError('cases must be a nonempty list')
    for case in cases:
        if not isinstance(case, dict) or not isinstance(case.get('input'), str):
            raise ValueError('each case must contain input')
        if not isinstance(case.get('prefix', []), list):
            raise ValueError('prefix must be a list')
    return cases




def fixture_category(name):
    matches = [(len(word), category) for category, spec in TAXONOMY.items()
               for word in spec['descriptors'] if normalize(word) in normalize(name)]
    return max(matches)[1] if matches else '未知'


def seed_memory(memory, fixtures):
    if fixtures is None:
        fixtures=[]
    memory.db.execute('DELETE FROM entity_versions')
    memory.db.execute('DELETE FROM entities')
    memory.db.commit()
    for index, fixture in enumerate(fixtures):
        name = fixture.get('name', fixture.get('canonical_name', ''))
        entity = dict(canonical_name=name, category=fixture.get('category', fixture_category(name)),
                      status='verified', confidence=fixture.get('confidence', .99),
                      direction=fixture.get('position', '未知'), evidence={'fixture': True})
        memory.record_understanding(dict(track_id='fixture' + str(index), t_first=1, t_last=2),
                                    dict(entity=entity),
                                    dict(box=[0, 0, 100, 100], frame_path='acceptance-fixture.jpg'))


def setup_case(memory, agent, case):
    memory.db.execute("UPDATE intents SET status='cancelled'")
    memory.db.commit()
    seed_memory(memory, case.get('fixture_memory'))
    for target in case.get('tasks', []):
        agent.add(target)
    for key, value in case.get('profiles', {}).items():
        memory.set_profile(key, value)
    for message in case.get('history', []):
        storage.say(memory, 0, 'text', message['role'], message['text'])
    if len(agent.tasks()) == 1 and case.get('history'):
        storage.put(memory, 'last', [agent.tasks()[0]['id']])
    if case.get('pending'):
        storage.put(memory, 'pending', case['pending'])


def task_effect(case, agent, before):
    tasks = agent.tasks()
    kinds = [task['kind'] for task in tasks]
    effect = case['effect']
    if effect == 'has_tasks':
        targets = [item['target'] for item in case.get('expected_actions', []) if item.get('target')]
        return all(rule_for(target)['kind'] in kinds for target in targets) and bool(tasks)
    if effect == 'replace':
        target = case['expected_actions'][0]['new_target']
        return rule_for(target)['kind'] in kinds and len(tasks) == before
    if effect == 'focus':
        exclusive = case['expected_actions'][0].get('mode') == 'exclusive'
        return bool(tasks) and tasks[0]['priority'] == 100 and (not exclusive or all(t['paused'] for t in tasks[1:]))
    checks = dict(two=len(tasks) == 2, empty=not tasks, unchanged=len(tasks) == before,
                  remove='咖啡店' not in kinds, toilet=kinds == ['厕所标识'],
                  coffee='咖啡店' in kinds and '奶茶店' not in kinds and '厕所标识' in kinds)
    return checks.get(effect)


def check(case, agent, before, reply):
    effect = case.get('effect')
    if effect is None:
        return None
    view = agent.state['agent']
    evidence = view.get('evidence', [])
    profiles = agent.m.rows('SELECT * FROM profile')
    if effect in {'has_tasks', 'replace', 'focus', 'two', 'empty', 'unchanged', 'remove', 'toilet', 'coffee'}:
        return task_effect(case, agent, before)
    if effect == 'clarify' and case.get('expected_actions', [{}])[0].get('action') == 'add_task':
        expected = [item['target'] for item in case['expected_actions']]
        present = all(agent.matching(target) for target in expected)
        return present or view['status'] == '待确认' and len(view['options']) >= 2
    if effect in {'clarify', 'confirm'}:
        return view['status'] == '待确认' and len(view['options']) >= 2 and len(agent.tasks()) == before
    if effect == 'profile':
        return any(profile['value'] == '咖啡' for profile in profiles)
    if effect == 'health':
        return any(profile['key'] == 'health' for profile in profiles)
    if effect == 'forgot_profile':
        return not profiles and not agent.m.rows('SELECT * FROM profile_history')
    if effect == 'forgot_memory':
        return view['status'] == '待确认' and storage.get(agent.m, 'pending', {}).get('type') == 'confirm'
    if effect == 'no_evidence':
        return not evidence and any(word in reply for word in ['没', '未', '无'])
    if effect == 'pending':
        return {item.get('kind') for item in evidence} >= {'奶茶店', '厕所标识'}
    if effect == 'summary':
        return any(item.get('kind') == 'summary' for item in evidence)
    if effect == 'yesterday':
        return bool(evidence) or '没有' in reply
    if effect in {'real_recall', 'recall'}:
        return bool(evidence) and all('screenshot' in item and 'confidence' in item for item in evidence)
    return None


def interpret_raw(raw):
    try:
        return validate(raw)
    except (ValueError, TypeError):
        return None


def execute_turn(agent, text, source, captured):
    captured.clear()
    started = time.monotonic()
    reply = agent.command(text, source)
    return dict(input=text, reply=reply, structure_retries=max(0,len(captured)-1), latency_s=time.monotonic() - started,
                state=copy.deepcopy(agent.state['agent']),
                model_raw=copy.deepcopy(captured[-1].get('raw',captured[-1]) if isinstance(captured[-1],dict) else captured[-1]) if captured else None,
                model_plan=copy.deepcopy(captured[-1].get('planning_raw')) if captured and isinstance(captured[-1],dict) else None,
                model_route=copy.deepcopy(captured[-1].get('routing')) if captured and isinstance(captured[-1],dict) else None)


def display_correct(view):
    from assistant.agent.cards import pages
    ps=view.get('pages',[view['reply']])
    return 1<=len(ps)<=3 and all(len(p)<=12 for p in ps) and ps[0]==view['reply'] and all(isinstance(x,str) and x for x in view.get('options',[]))


def understanding_correct(case,plan):
    expected=case.get('expected_actions',[])
    actual=plan['actions']
    if not expected:return None
    if expected[0].get('action')=='clarify':
        return plan['analysis']['ambiguous'] or plan['analysis']['conflict']
    def canonical(a):
        a=dict(a);op=a.get('action');result={'action':op}
        for key in ('target','old_target','new_target'):
            if a.get(key):
                rule=rule_for(a[key]) or rule_for(a[key].removeprefix('找'));result[key]=rule['kind'] if rule else normalize(a[key])
        for key in ('mode','scope','kind','value','target_type','day_offset'):
            if key in a:
                compiled=rule_for(a[key]) if key=='value' else None
                result[key]=compiled['kind'] if compiled else a[key]
        return result
    op=expected[0].get('action')
    expected_type={'set_profile':'profile','query_memory':'memory','confirm':'answer_pending','cancel':'answer_pending'}.get(op,'task')
    if op=='forget':expected_type={'forgot_profile':'profile','forgot_memory':'memory'}.get(case.get('effect'),'task')
    if op!='none' and plan['analysis']['type']!=expected_type:return False
    # Score declared semantic fields, independent of executor corrections.
    return len(actual)==len(expected) and all(all(canonical(a).get(k)==v for k,v in canonical(e).items()) for a,e in zip(actual,expected))


def run_case(case, brain):
    captured = []
    def measured_brain(context):
        response = brain(context)
        if not context.get('mode'):
            captured.append(response)
        return response
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'memory.sqlite'
        memory = UnifiedMemory(path, 'acceptance', case.get('day', '2026-11-07'))
        agent = Agent(memory, measured_brain if brain else None)
        try:
            setup_case(memory, agent, case)
            prefix = [execute_turn(agent, text, case.get('source', 'text'), captured)
                      for text in case.get('prefix', [])]
            before = len(agent.tasks())
            turn = execute_turn(agent, case['input'], case.get('source', 'text'), captured)
            raw_plan = interpret_raw(turn['model_raw'])
            turn.update(id=case.get('id'), context=case, prefix=prefix, tasks=agent.tasks(),
                        profiles=memory.rows('SELECT * FROM profile'),
                        profile_history=memory.rows('SELECT * FROM profile_history'),
                        before_tasks=before,
                        pass_effect=check(case, agent, before, turn['reply']),
                        raw_actions_match=bool(raw_plan and understanding_correct(case,raw_plan)),
                        pass_understanding=bool(raw_plan and understanding_correct(case,raw_plan)),
                        pass_display=display_correct(agent.state['agent']))
            return turn
        finally:
            memory.close()


def run(brain=None, filename='offline.json', cases_path=None, out_path=None):
    cases = load_cases(cases_path or HERE / 'cases.json')
    output = Path(out_path or HERE / filename)
    output.parent.mkdir(parents=True, exist_ok=True)
    results = []
    for case in cases:
        results.append(run_case(case, brain))
        output.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    return results


def summary(results):
    turns = [turn for result in results for turn in result['prefix'] + [result]]
    return dict(cases=len(results),
                understanding_correct=sum(r.get('pass_understanding') is True for r in results),
                execution_correct=sum(r['pass_effect'] is True for r in results),
                display_contract_correct=sum(r.get('pass_display') is True for r in results),
                raw_actions_strict=sum(result['raw_actions_match'] for result in results),
                final_effect_correct=sum(result['pass_effect'] is True for result in results),
                effect_unscored=sum(result['pass_effect'] is None for result in results),
                fallback_final=sum(result['state']['fallback'] for result in results),
                fallback_all_turns=sum(turn['state']['fallback'] for turn in turns),
                model_calls=sum(1+t.get('structure_retries',0) for t in turns),
                structure_retries=sum(t.get('structure_retries',0) for t in turns))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--cases', type=Path, default=HERE / 'cases.json')
    parser.add_argument('--out', type=Path, default=HERE / 'offline-agent2.json')
    arguments = parser.parse_args()
    print(json.dumps(summary(run(cases_path=arguments.cases, out_path=arguments.out))))
