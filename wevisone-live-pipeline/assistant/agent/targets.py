"""Ground model targets in configured taxonomy and persisted data, never utterances."""
import difflib
import json
import re
import unicodedata

from assistant.intents.matching import TAXONOMY


def normalize(value):
    return re.sub(r'\W+', '', unicodedata.normalize('NFKC', str(value))).lower()


def taxonomy_matches(target):
    normalized = normalize(target)
    return [name for name, spec in TAXONOMY.items()
            if normalized and normalized in
            {normalize(item) for item in [name] + spec['descriptors']}]


def category_rule(category):
    spec=TAXONOMY[category]
    kind=spec.get('visual_kind','category')
    return dict(kind=category,rule=dict(categories=[category],canonical_contains=None,target_kind=kind,visual_description=spec.get('definition',category),target=category),queries=[spec.get('definition',category)] if kind in {'object','icon'} else [])


def entity_matches_target(entity, target):
    name = normalize(entity['canonical_name'])
    return normalize(target) == name or entity['category'] in taxonomy_matches(target)


def task_matches(task, target):
    rule = json.loads(task['rule'])
    names = [str(task['id']), task['request'], task['kind'], rule.get('canonical_contains')]
    if normalize(target) in {normalize(name) for name in names if name}:
        return True
    return task['kind'] in taxonomy_matches(target)


def closest(target, values):
    values = list(dict.fromkeys(values))
    ranked = sorted(values, key=lambda item: difflib.SequenceMatcher(
        None, normalize(target), normalize(item)).ratio(), reverse=True)
    return ranked[:6]


def rule_for(target, entities=(), tasks=()):
    categories = taxonomy_matches(target)
    if len(categories) == 1:
        return category_rule(categories[0])
    for task in tasks:
        if task_matches(task, target):
            return dict(kind=task['kind'], rule=json.loads(task['rule']),
                        queries=json.loads(task['queries']))
    for entity in entities:
        if normalize(entity['canonical_name']) == normalize(target):
            return dict(kind='按名称查找', queries=[],
                        rule=dict(categories=[], canonical_contains=entity['canonical_name']))
    return None
