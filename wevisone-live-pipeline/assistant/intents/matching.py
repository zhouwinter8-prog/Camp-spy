"""Configuration-driven intent rules and perception queries; no brand exceptions."""
import json
import re
from assistant.perception.tracking import normalize, text_similarity
from assistant.understanding.text_classifier import TAXONOMY

def _compile_clause(request):
    named = re.search('(?:找|找到|寻找)(.+?)(?:吃饭|用餐|就餐)[。！？ ]*$', request)
    if named:
        name = re.sub('^(?:到|一家|一个|一间)\\s*', '', named[1]).strip('"“” ')
        if len(name) >= 2:
            return [dict(kind='按名称查找', rule=dict(categories=[], canonical_contains=name), queries=[])]
    found = []
    for category, spec in TAXONOMY.items():
        hits = [s for s in spec['descriptors'] if s.lower() in request.lower()]
        if hits:
            found.append((max(map(len, hits)), category, spec))
    result = []
    for length, category, spec in sorted(found, reverse=True):
        if category == '餐厅' and any((r['kind'] in ['奶茶店', '咖啡店', '茶叶店'] for r in result)):
            continue
        result.append(dict(kind=category, rule=dict(categories=[category], canonical_contains=None), queries=spec['queries']))
    if not result:
        match = re.search('(?:找|留意|看看)(.{2,30})', request)
        if match:
            result = [dict(kind='按名称查找', rule=dict(categories=[], canonical_contains=match[1].strip('。！？ ')), queries=[])]
    return result

def compile_intents(request):
    result = []
    for clause in re.split('[,，;；\\n]|然后|并且|以及', request):
        clause = clause.strip()
        if not clause:
            continue
        for compiled in _compile_clause(clause):
            if compiled not in result:
                result.append(dict(compiled, request=clause))
    return result

def entity_matches(entity, rule, candidate=False):
    category = entity['category'].split('（')[0]
    semantic = any((category == c.split('（')[0] for c in rule.get('categories', [])))
    from assistant.intents.realtime_policy import name_candidate
    literal = bool(rule.get('canonical_contains') and (name_candidate(entity.get('canonical_name', ''), rule['canonical_contains']) if candidate else normalize(rule['canonical_contains']) in normalize(entity.get('canonical_name', ''))))
    # An open category may also be directly named by visible text. This keeps
    # literal evidence usable when the model describes a proper name as a class.
    target=rule.get('target','')
    observed=bool(target and rule.get('target_kind')=='category' and not any(c in TAXONOMY for c in rule.get('categories',[])) and normalize(target) in normalize(entity.get('canonical_name','')))
    return literal if rule.get('canonical_contains') else semantic or observed

def coarse_relevance(track, intents):
    if not intents:
        return 0.0
    best = 0.0
    for intent in intents:
        query = json.loads(intent['queries']) if isinstance(intent.get('queries'), str) else intent.get('queries', [])
        if track['kind'] == 'object' and track.get('query') in query:
            best = max(best, track['best_view']['confidence'])
        for text in track['texts']:
            best = max(best, text_similarity(text['text'], intent.get('request', '')))
        rule = json.loads(intent['rule']) if isinstance(intent.get('rule'), str) else intent.get('rule', {})
        if rule.get('canonical_contains'):
            for text in track['texts']:
                best = max(best, text_similarity(text['text'], rule['canonical_contains']))
    return best

def perception_queries(intents):
    return list(dict.fromkeys((q for i in intents for q in (json.loads(i['queries']) if isinstance(i['queries'], str) else i['queries']))))
