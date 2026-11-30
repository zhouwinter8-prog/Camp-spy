"""No cloud: replay cached class/precise results with measured batch service time.
Does not claim native latency or first-human-readability equivalence.
"""
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.scheduling.queue import TrackScheduler
from assistant.intents.matching import compile_intents, entity_matches
from eval.diagnostics.two_stage import evaluate_two_stage
tracks = json.loads((ROOT / 'runtime/refactor2/cached-roles/tracks.json').read_text())['tracks']
folder = ROOT / 'runtime/refactor2/cached-roles'
coarse = json.loads((folder / 'coarse.json').read_text())
classification = {r['text']: r for r in coarse['results']}
precise = json.loads((folder / 'precise.json').read_text())
results = {r['track_id']: r for b in precise for r in b['results']}
durations = [b['gpu_seconds'] for b in precise]
from assistant.understanding.text_classifier import text_key
alerts = []
records = []
missing = 0
for t in tracks:
    hits = []
    for v in t['views']:
        for part in v.get('parts', []):
            c = classification.get(text_key(part.get('text', '')))
            if c and any((entity_matches(dict(category=c['category'], canonical_name=c['text']), intent['rule']) for intent in compile_intents('想喝奶茶，找厕所'))):
                hits.append((v, c))
    if hits:
        v, c = min(hits, key=lambda p: p[0]['source_ts'])
        hint_at = v['source_ts'] + 0.7
        a = dict(stage='hint', category=c['category'], canonical_name=c['text'], track_ids=[t['track_id']], source_ts=v['source_ts'], available_source_ts=hint_at)
        alerts.append(a)
        fine = results.get(t['track_id'], {}).get('entity')
        related = fine and fine['status'] == 'verified' and any((entity_matches(fine, i['rule']) for i in compile_intents('想喝奶茶，找厕所')))
        outcome = 'confirmed' if related else 'retracted' if fine and fine['category'] != '未知' else 'timeout'
        records.append(dict(track_id=t['track_id'], outcome=outcome))
        if related:
            alerts.append(dict(a, stage='confirm', canonical_name=fine['canonical_name'], category=fine['category'], available_source_ts=hint_at + max(durations)))
entities = [dict(r['entity'], box=t['best_view']['box'], t_first=t['t_first'], t_last=t['t_last']) for t in tracks if (r := results.get(t['track_id'])) and r['entity']['status'] == 'verified']
data = dict(tracks=tracks, entities=entities, alerts=alerts, hint_records=records, gpu_calls=sum((len(b['calls']) for b in precise)) + len(coarse['calls']), gpu_requests=len(precise) + 1, gpu_seconds=sum(durations) + coarse['gpu_seconds'], qa=[], cache_replay=True, native_hud=False, notes=['Conditional cached service estimate uses 0.7s CPU+RPC and worst measured batch time, no queue contention/native renderer. Not an observed live SLO. Does not include object glyph jobs.'])
(folder / 'evaluation-export.json').write_text(json.dumps(data, ensure_ascii=False, indent=2))
truth = json.loads((ROOT / 'eval/ground_truth.draft.json').read_text())
r = evaluate_two_stage(data, truth)
(folder / 'metrics2.json').write_text(json.dumps(r, ensure_ascii=False, indent=2))
print(json.dumps(r['two_stage'], ensure_ascii=False, indent=2))
