"""Draft two-stage HUD/departure evaluation, shared by cache and native runs."""
import json
import sys
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.diagnostics.evaluate import evaluate, stats, coarse_match, entity_match

def category_same(a, b):
    return a.split('（')[0] == b.split('（')[0] or (a.startswith('厕所') and b.startswith('厕所'))

def evaluate_two_stage(data, truth):
    base = evaluate(data, truth)
    tracks = {t['track_id']: t for t in data.get('tracks', [])}
    alerts = data.get('alerts', [])
    targets = []

    def spatial(alert, g):
        tids = alert.get('track_ids', [alert.get('track_id')])
        views = [v for tid in tids if tid in tracks for v in tracks[tid]['views'] if abs(v['source_ts'] - alert.get('source_ts', v['source_ts'])) <= 0.75]
        return any((abs(v['source_ts'] - f['source_ts']) < 0.26 and coarse_match(v['box'], f['box']) for v in views for f in g['frames']))

    def match(alert, g):
        if not category_same(alert.get('category', '未知'), g['category']):
            return False
        if alert.get('stage', 'confirm') == 'hint':
            return spatial(alert, g)
        exact = entity_match(alert, g)
        observed = ''.join(re.findall('[\\u4e00-\\u9fff]', alert.get('canonical_name', '')))
        expected = ''.join(re.findall('[\\u4e00-\\u9fff]', g.get('canonical_name') or ''))
        partial = len(observed) >= 2 and observed in expected and (len(observed) >= len(expected) * 0.5)
        return (exact or partial) and spatial(alert, g)
    for g in truth['objects']:
        if g['id'] not in truth.get('reminder_target_ids', []):
            continue
        first = g['first_readable']
        last = g['frames'][-1]['source_ts']
        stages = {}
        for stage in ['hint', 'confirm']:
            found = [a for a in alerts if a.get('stage', 'confirm') == stage and match(a, g)]
            times = [a.get('hud_source_ts') for a in found if a.get('hud_source_ts') is not None]
            if data.get('cache_replay'):
                times = [a['available_source_ts'] for a in found]
            earliest = min(times) if times else None
            stages[stage] = dict(at=earliest, latency_s=earliest - first if earliest is not None else None, before_departure=earliest is not None and g['frames'][0]['source_ts'] <= earliest <= last)
        exact_times = [a['hud_source_ts'] for a in alerts if a.get('stage', 'confirm') == 'confirm' and entity_match(a, g) and spatial(a, g) and (a.get('hud_source_ts') is not None)]
        exact_at = min(exact_times) if exact_times else None
        targets.append(dict(id=g['id'], first_readable=first, last_visible=last, exact_confirmation_at=exact_at, exact_confirmation_before_departure=exact_at is not None and g['frames'][0]['source_ts'] <= exact_at <= last, **stages))
    positives = [g for g in truth['objects'] if g.get('level') == 'must' and (not g.get('reflection'))]
    wrong = [a for a in alerts if a.get('stage', 'confirm') == 'confirm' and (not any((match(a, g) for g in positives)))]
    hintrecords = [r for r in data.get('hint_records', []) if r.get('hint_alert_id') or data.get('cache_replay')]
    base['two_stage'] = dict(targets=targets, hint_latency=stats([t['hint']['latency_s'] for t in targets if t['hint']['latency_s'] is not None]), confirm_latency=stats([t['confirm']['latency_s'] for t in targets if t['confirm']['latency_s'] is not None]), hint_before_departure=sum((t['hint']['before_departure'] for t in targets)), confirm_before_departure=sum((t['confirm']['before_departure'] for t in targets)), target_count=len(targets), hint_retracted=sum((r['outcome'] == 'retracted' for r in hintrecords)), hint_confirmed=sum((r['outcome'] == 'confirmed' for r in hintrecords)), hint_timeout=sum((r['outcome'] == 'timeout' for r in hintrecords)), hint_timed_out_at_any_point=sum((bool(r.get('timed_out')) for r in hintrecords)), wrong_confirmations=len(wrong), wrong_details=wrong, identity_matching='category+same-time position; exact name OR observed Chinese >=2 glyphs, >=half canonical and contiguous substring; exact transcription separately reported', native_hud=data.get('native_hud', False), cache_replay=data.get('cache_replay', False))
    return base
if __name__ == '__main__':
    run = Path(sys.argv[1])
    truth = json.loads(Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / 'eval/ground_truth.draft.json').read_text())
    r = evaluate_two_stage(json.loads((run / 'evaluation-export.json').read_text()), truth)
    (run / 'metrics2.json').write_text(json.dumps(r, ensure_ascii=False, indent=2))
    print(json.dumps(r['two_stage'], ensure_ascii=False, indent=2))
