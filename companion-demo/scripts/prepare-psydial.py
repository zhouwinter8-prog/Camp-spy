"""Prepare pinned public D4 locally; never execute upstream code."""
import collections
import hashlib
import json
import pathlib
import re
import statistics

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'datasets' / 'psydial'
EXPECTED = '29bfa723645f3c7213d00e34042c164545b27629487253fa6ebec97c7f3638b9'

def normalize(messages):
    cleaned = []
    for m in messages:
        if m.get('role') == 'system':
            continue  # Upstream therapist identity must not replace the companion.
        if m.get('role') not in ('user', 'assistant') or not isinstance(m.get('content'), str) or not m['content'].strip():
            raise ValueError('invalid message')
        expected = 'user' if len(cleaned) % 2 == 0 else 'assistant'
        if m['role'] != expected:
            raise ValueError('non-alternating roles')
        cleaned.append({'role': m['role'], 'content': m['content'].strip()})
    if len(cleaned) < 12 or len(cleaned) % 2:
        raise ValueError('too short or incomplete')
    return cleaned

def prepare():
    raw = (ROOT / 'PsyDial-D4.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != EXPECTED:
        raise ValueError('download/checksum required')
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError('unexpected top-level schema')
    groups = collections.defaultdict(list)
    seen = set(); rejected = collections.Counter(); systems = 0
    for row in data:
        try:
            messages = row['messages']
            systems += sum(m.get('role') == 'system' for m in messages)
            cleaned = normalize(messages)
            serialized = json.dumps(cleaned, ensure_ascii=False, sort_keys=True)
            digest = hashlib.sha256(serialized.encode()).hexdigest()
            if digest in seen:
                rejected['exact_duplicate'] += 1; continue
            seen.add(digest)
            # Keep dialogues with identical opening user context in the same split.
            opening = ''.join(m['content'] for m in cleaned if m['role'] == 'user')[:180]
            group = hashlib.sha256(re.sub(r'\s+', '', opening).encode()).hexdigest()
            groups[group].append({'id': digest, 'group': group, 'messages': cleaned})
        except (KeyError, TypeError, ValueError):
            rejected['invalid_or_incomplete'] += 1
    keys = sorted(groups, key=lambda k: hashlib.sha256(('psydial-demo-v1:' + k).encode()).hexdigest())
    valid_end, test_end = max(1, int(len(keys) * .1)), max(2, int(len(keys) * .2))
    splits = {name: [] for name in ('train', 'valid', 'test')}
    for i, key in enumerate(keys):
        split = 'valid' if i < valid_end else 'test' if i < test_end else 'train'
        splits[split].extend(groups[key])
    for name, rows in splits.items():
        with (ROOT / (name + '.jsonl')).open('w', encoding='utf-8') as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
    lengths = [len(r['messages']) for rows in splits.values() for r in rows]
    source = json.loads((ROOT / 'source.json').read_text(encoding='utf-8'))
    manifest = {
        'name': 'PsyDial D4', 'dialogues': len(lengths), 'rawDialogues': len(data),
        'meanMessages': round(statistics.mean(lengths), 2), 'minMessages': min(lengths), 'maxMessages': max(lengths),
        'splits': {name: len(rows) for name, rows in splits.items()}, 'rejected': dict(rejected),
        'removedSystemMessages': systems, 'grouping': 'exact dialogue dedup + normalized first 180 user-content characters grouped; approximate duplicates not exhaustively detected',
        'sourceRevision': source['revision'], 'sourceSHA256': EXPECTED,
        'datasetLicense': source['datasetLicense'], 'repositoryLicense': source['repositoryLicense'],
        'weightTraining': False, 'runtimeSampleInjection': False,
        'splitNote': 'Locally constructed splits of upstream D4 train; not official D101 benchmark. Valid for tuning, test reserved.'
    }
    (ROOT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(manifest, ensure_ascii=False))

if __name__ == '__main__':
    prepare()
