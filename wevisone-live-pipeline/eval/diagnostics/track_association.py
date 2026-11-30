"""Dominant truth association to avoid counting one nearby track against many signs.
Raw coarse counts remain alongside this diagnostic; never changes production tracks.
"""
import json
import sys
import math
import statistics
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.diagnostics.evaluate import coarse_match
from assistant.perception.tracking import text_similarity

def associate(tracks, truth):
    assignments = []
    counts = {g['id']: [] for g in truth['objects'] if g.get('level') == 'must'}
    for t in tracks:
        choices = []
        for g in truth['objects']:
            if g.get('reflection') or t['kind'] != g.get('kind', 'text'):
                continue
            score = 0.0
            hits = 0
            for v in t['views']:
                f = next((f for f in g['frames'] if abs(f['source_ts'] - v['source_ts']) < 0.26), None)
                if f is None or not coarse_match(v['box'], f['box']):
                    continue
                a, b = (v['box'], f['box'])
                dx = abs((a[0] + a[2] - b[0] - b[2]) / 2) / max(30, (b[2] - b[0]) / 2)
                dy = abs((a[1] + a[3] - b[1] - b[3]) / 2) / max(20, (b[3] - b[1]) / 2)
                geometric = 1 / (1 + dx + dy)
                lexical = text_similarity(v.get('text', ''), g.get('canonical_name') or '')
                score += geometric * (1 + lexical)
                hits += 1
            if hits:
                choices.append((score, g['id']))
        if choices:
            score, ident = max(choices)
            assignments.append(dict(track_id=t['track_id'], truth_id=ident, score=score, texts=[o['text'] for o in t['texts']], readable=t['first_readable'] is not None))
            if ident in counts:
                counts[ident].append(t['track_id'])
    covered = [v for v in counts.values() if v]
    return dict(method='one dominant truth per track using time, coarse position and text agreement; raw coarse metric separately retained', per_truth=counts, fragmentation=statistics.mean(map(len, covered)) if covered else None, assignments=assignments)
if __name__ == '__main__':
    tracks = json.loads(Path(sys.argv[1]).read_text())['tracks']
    truth = json.loads((ROOT / 'eval/ground_truth.draft.json').read_text())
    r = associate(tracks, truth)
    Path(sys.argv[2]).write_text(json.dumps(r, ensure_ascii=False, indent=2))
    print(r['fragmentation'], r['per_truth'])
