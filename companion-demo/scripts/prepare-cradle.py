import collections
import hashlib
import json
import pathlib
import re
import sys
BASE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / 'vendor' / 'datasets'))
import pyarrow.parquet as pq
ROOT = BASE / 'datasets' / 'cradle'

def prepare():
    source = json.loads((ROOT / 'source.json').read_text(encoding='utf-8'))
    splits = {}
    for file in source['files']:
        split = file['split']; path = ROOT / (split + '.parquet')
        if hashlib.sha256(path.read_bytes()).hexdigest() != file['sha256']:
            raise ValueError('Checksum mismatch')
        rows = pq.read_table(path).to_pylist(); dialogues = []; current = []
        for row in rows:
            if row['turn_id'] == 0 and current:
                dialogues.append(current); current = []
            if row['turn_id'] != len(current):
                raise ValueError('Broken turn boundary')
            match = re.match(r'^(User|Listener):\s*([\s\S]+)', row['text'])
            if not match and not current:
                raise ValueError('Unknown initial speaker')
            current.append({'turn_id': row['turn_id'], 'role': ('user' if match[1] == 'User' else 'assistant') if match else current[-1]['role'], 'content': match[2] if match else row['text'], 'inferredContinuation': not bool(match), 'labels': [x.strip() for x in row['labels'].split(';') if x.strip()]})
        if current:
            dialogues.append(current)
        label_counts = collections.Counter()
        with (ROOT / (split + '.jsonl')).open('w', encoding='utf-8') as f:
            for i, turns in enumerate(dialogues):
                for turn in turns:
                    label_counts.update(turn['labels'])
                f.write(json.dumps({'id': f'{split}-{i:04}', 'turns': turns}, ensure_ascii=False) + '\n')
        splits[split] = {'dialogues': len(dialogues), 'turns': len(rows), 'continuationRows': sum(t['inferredContinuation'] for d in dialogues for t in d), 'labels': dict(label_counts)}
    manifest = {**source, 'name': 'CRADLE-Dialogue', 'splits': splits, 'testUsage': 'reserved; no tuning or sample selection', 'method': 'reference label schema + API classifier + narrow local fallback; no specialized weights loaded'}
    (ROOT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({name: {k: v for k, v in value.items() if k != 'labels'} for name, value in splits.items()}))

if __name__ == '__main__':
    prepare()
