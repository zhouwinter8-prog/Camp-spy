"""Failure-only, deliberately limited fallback using taxonomy and generic syntax."""
from assistant.agent.targets import TAXONOMY, normalize


def action(name, **fields):
    return dict(action=name, **fields)


def plan(*actions, reply='已按规则处理', confirm=False):
    return dict(actions=list(actions), needs_confirm=confirm, reply=reply)


def descriptor_targets(text):
    matches = []
    for category, spec in TAXONOMY.items():
        lengths = [len(word) for word in spec['descriptors']
                   if normalize(word) in normalize(text)]
        if lengths:
            matches.append((max(lengths), category))
    return [category for _, category in sorted(matches, reverse=True)]


def fallback(text):
    targets=descriptor_targets(text)
    return plan(*(action('add_task',target=t) for t in targets)) if targets else plan(action('none'))
