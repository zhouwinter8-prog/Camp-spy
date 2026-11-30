"""Prepare official EmpatheticDialogues files. No remote Python code is executed."""
import argparse
import collections
import hashlib
import json
import pathlib
import re
import sqlite3
import tarfile

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'datasets' / 'empatheticdialogues'
SOURCE = 'https://dl.fbaipublicfiles.com/parlai/empatheticdialogues/empatheticdialogues.tar.gz'
ARCHIVE_SHA256 = '56f234d77b7dd1f005fd365bb17769cfe346c3c84295b69bc069c8ccb83be03d'

def clean(value):
    return value.replace('_comma_', ',').replace('_pipe_', '|').strip()

def read_rows(path):
    # The original format escapes commas as _comma_; validation/test add candidate
    # columns after tags. Only the documented first eight fields are consumed.
    with path.open(encoding='utf-8') as stream:
        header = stream.readline().strip().split(',')
        if header[:8] != ['conv_id', 'utterance_idx', 'context', 'prompt', 'speaker_idx', 'utterance', 'selfeval', 'tags']:
            raise ValueError('Unexpected dataset schema')
        for line in stream:
            fields = line.rstrip('\r\n').split(',')
            if len(fields) < 8:
                raise ValueError('Malformed record')
            yield {'conv_id': fields[0], 'index': int(fields[1]), 'emotion': fields[2], 'situation': clean(fields[3]), 'speaker': fields[4], 'text': clean(fields[5])}

def usable_reply(text):
    if not 20 <= len(text) <= 420:
        return False
    if re.search(r'\b(fuck\w*|shit\w*|bitch\w*|idiot|stupid|kill yourself)\b', text, re.I):
        return False
    if re.search(r"\b(my (wife|husband|child|kids|son|daughter|family|friend|mom|dad|dog|cat)|when i|i have been|i've been|i had|i know exactly)\b", text, re.I):
        return False
    return bool(re.search(r'\b(sorry|sounds|feel|felt|must|understand|glad|happy|great|congratulations|exciting|proud|tough|hard|wonderful|nice|amazing|hope|understandable)\b', text, re.I))

def prepare(root=ROOT):
    root.mkdir(parents=True, exist_ok=True)
    archive = root / 'empatheticdialogues.tar.gz'
    if not archive.exists() or hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError('Official archive missing or checksum differs; download/verify before import')
    with tarfile.open(archive, 'r:gz') as tar:
        for name in ('train.csv', 'valid.csv', 'test.csv'):
            member = tar.getmember('empatheticdialogues/' + name)
            if not member.isfile() or member.size > 100_000_000:
                raise ValueError('Invalid archive member')
            (root / name).write_bytes(tar.extractfile(member).read())
    pairs = {}
    stats = {}
    conversation_sets = {}
    for split in ('train', 'valid', 'test'):
        rows = list(read_rows(root / (split + '.csv')))
        convs = {r['conv_id'] for r in rows}
        conversation_sets[split] = convs
        selected = []
        previous = None
        for row in rows:
            if previous and row['conv_id'] == previous['conv_id'] and row['index'] == 2 and previous['index'] == 1 and row['speaker'] != previous['speaker']:
                if usable_reply(row['text']) and 8 <= len(previous['text']) <= 800:
                    selected.append({'conv_id': row['conv_id'], 'turn': row['index'], 'emotion': row['emotion'], 'situation': row['situation'], 'user': previous['text'], 'assistant': row['text']})
            previous = row
        pairs[split] = selected
        stats[split] = {'utterances': len(rows), 'conversations': len(convs), 'eligible_pairs': len(selected), 'emotions': dict(sorted(collections.Counter(r['emotion'] for r in rows).items())), 'sha256': hashlib.sha256((root / (split + '.csv')).read_bytes()).hexdigest()}
    for left, right in (('train', 'valid'), ('train', 'test'), ('valid', 'test')):
        if conversation_sets[left] & conversation_sets[right]:
            raise ValueError('Conversation split overlap: ' + left + '/' + right)
    # A train-only FTS index; evaluation splits never enter runtime retrieval.
    index_path = root / 'examples.sqlite'
    temp = root / 'examples.build.sqlite'
    if temp.exists():
        temp.unlink()
    with sqlite3.connect(temp) as db:
        db.execute('CREATE TABLE examples(id INTEGER PRIMARY KEY, conv_id TEXT, turn INTEGER, emotion TEXT, situation TEXT, user TEXT, assistant TEXT, split TEXT CHECK(split="train"))')
        db.execute('CREATE VIRTUAL TABLE search USING fts5(emotion, situation, user, content="examples", content_rowid="id", tokenize="porter unicode61")')
        db.executemany('INSERT INTO examples(conv_id,turn,emotion,situation,user,assistant,split) VALUES(?,?,?,?,?,?,"train")', [(r['conv_id'], r['turn'], r['emotion'], r['situation'], r['user'], r['assistant']) for r in pairs['train']])
        db.execute('INSERT INTO search(search) VALUES("rebuild")')
        db.execute('CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT)')
        db.execute('INSERT INTO metadata VALUES("source",?)', (SOURCE,))
    db.close()
    temp.replace(index_path)
    # Optional future supervised fine-tuning material, separated by official split.
    for split, values in pairs.items():
        with (root / ('sft-' + split + '.jsonl')).open('w', encoding='utf-8') as out:
            for r in values:
                record = {'source': 'EmpatheticDialogues', 'split': split, 'conv_id': r['conv_id'], 'emotion': r['emotion'], 'messages': [{'role': 'system', 'content': 'Respond with empathy to the situation shared. Avoid inventing personal experiences.'}, {'role': 'user', 'content': r['user']}, {'role': 'assistant', 'content': r['assistant']}]}
                out.write(json.dumps(record, ensure_ascii=False) + '\n')
    manifest = {'dataset': 'EmpatheticDialogues', 'source': SOURCE, 'repository': 'https://github.com/facebookresearch/EmpatheticDialogues', 'license': 'CC-BY-NC-4.0', 'language': 'en', 'archive_sha256': ARCHIVE_SHA256, 'splits': stats, 'runtime_split': 'train', 'runtime_examples': len(pairs['train']), 'emotion_count': len(stats['train']['emotions']), 'processing': 'comma placeholder restoration, first listener-turn pairing, heuristic length/language quality filtering; no translation or model-weight training', 'split_overlap': 0}
    (root / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(manifest, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=pathlib.Path, default=ROOT)
    prepare(parser.parse_args().root)
