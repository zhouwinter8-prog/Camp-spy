"""One evaluator for legacy frame pipelines and track pipeline exports.
All denominators, draft status, missing metrics and SLO misses are explicit.
"""
import argparse
import json
import math
import sqlite3
import statistics
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def norm(s):
    return re.sub('[^a-z0-9\\u4e00-\\u9fff]', '', s.lower().translate(str.maketrans('馬業廁', '马业厕')))

def stats(v):
    if not v:
        return dict(n=0, p50=None, p90=None, max=None)
    v = sorted(v)
    p = (len(v) - 1) * 0.9
    i = int(p)
    return dict(n=len(v), p50=statistics.median(v), p90=v[i] + (v[min(i + 1, len(v) - 1)] - v[i]) * (p - i), max=max(v))

def overlap(a, b):
    inter = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    aa = max(1, (a[2] - a[0]) * (a[3] - a[1]))
    bb = max(1, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / (aa + bb - inter) if inter else 0

def coarse_match(a, b):
    ax = (a[0] + a[2]) / 2
    ay = (a[1] + a[3]) / 2
    bx = (b[0] + b[2]) / 2
    by = (b[1] + b[3]) / 2
    inter = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return (abs(ax - bx) <= max(80, (b[2] - b[0]) * 0.6) or inter / max(1, (b[2] - b[0]) * (b[3] - b[1])) >= 0.2) and abs(ay - by) <= max(55, (b[3] - b[1]) * 0.6)

def load_run(root):
    if (root / 'evaluation-export.json').exists():
        return json.loads((root / 'evaluation-export.json').read_text())
    c = sqlite3.connect(root / 'memory.sqlite')
    c.row_factory = sqlite3.Row
    ev = [dict(r) for r in c.execute('select * from events order by id')]
    events = lambda t: [dict(json.loads(e['payload']), event_at=e['at']) for e in ev if e['type'] == t]
    results = events('inference_complete')
    scans = events('cpu_scan')
    obs = [dict(r) for r in c.execute('select * from observations')]
    tracks = []
    detections = [dict(source_ts=s['source_ts'], box=o['box'], text=o['text']) for s in scans for o in s['result']['texts']] if scans else [dict(source_ts=o['source_ts'], box=json.loads(o['box']), text=o['text']) for o in obs]
    entities = [dict(canonical_name=o['text'], category={'tea': '奶茶店', 'restroom': '厕所标识'}.get(o['kind'], '未知'), t_first=o['source_ts'], t_last=o['source_ts'], box=json.loads(o['box']), available=o['available'], screenshot=None) for o in obs if o['verified']]
    starts = {s['frame_id']: s['started'] for s in events('verification_start')}
    calls = sum((len(r['result']['calls']) for r in results))
    alerts = []
    for a in events('alert'):
        r = next((r for r in results if r['frame_id'] == a['frame_id']), None)
        ack = next((d for d in events('display_ack') if d['frame_id'] == a['frame_id']), None)
        if r:
            alerts.append(dict(canonical_name=next((o['text'] for o in r['result']['observations'] if o.get('verified')), ''), category='厕所指引（直行）' if '厕所' in a['text'] else '奶茶店', source_ts=a['source_ts'], hud_source_ts=a['source_ts'] + ack['displayed_at'] - r['received'] if ack else None))
    return dict(legacy=True, tracks=tracks, detections=detections, entities=entities, alerts=alerts, gpu_calls=calls, gpu_requests=len(results), gpu_seconds=sum((r['result']['finished_at'] - r['result']['started_at'] for r in results)), qa=[], notes=['旧运行没有轨迹或统一实体 ID，碎片率不适用，verified 观测不能直接视为去重实体'])

def entity_match(e, g):
    ec = e.get('category', '').split('（')[0]
    gc = g['category'].split('（')[0]
    functional = lambda c: c.startswith('厕所') or c in ['出口标识', '洗手设施', '自动取款机', '地铁入口', '充电设施']
    same = ec == gc or (ec.startswith('厕所') and gc.startswith('厕所'))
    name_ok = functional(gc) or norm(e.get('canonical_name', '')) == norm(g['canonical_name'])
    if not same or not name_ok:
        return False
    if functional(gc):
        first = e.get('source_ts', e.get('t_first', 0))
        last = e.get('source_ts', e.get('t_last', first))
        return last >= g['frames'][0]['source_ts'] - 1 and first <= g['frames'][-1]['source_ts'] + 1
    return True

def evaluate(data, truth):
    objects = [g for g in truth['objects'] if g.get('level', 'must') == 'must' and (not g.get('reflection'))]
    tracks = data.get('tracks', [])
    legacy = data.get('legacy', False)
    detections = data.get('detections', []) if legacy else [dict(d, track_id=t['track_id'], kind=t['kind']) for t in tracks for d in t['views']]
    coverage = {}
    mapping = {}
    for g in objects:
        ids = set()
        hit_frames = set()
        for f in g['frames']:
            for d in detections:
                if g.get('kind', 'text') == d.get('kind', 'text') and abs(d['source_ts'] - f['source_ts']) < 0.26 and coarse_match(d['box'], f['box']):
                    ids.add(d.get('track_id', 'legacy'))
                    hit_frames.add(f['frame_id'])
        coverage[g['id']] = dict(covered=bool(ids), track_count=len(ids) if not legacy else None, frame_fraction=len(hit_frames) / len(g['frames']))
        mapping[g['id']] = ids
    known = [g for g in objects if g['canonical_name']]
    entities = data.get('entities', [])
    matched = {g['id']: [e for e in entities if entity_match(e, g)] for g in known}
    classified = [e for e in entities if e.get('status', 'verified') == 'verified' and (not e.get('reflection'))]
    correct = sum((any((entity_match(e, g) for g in known)) for e in classified))
    targets = []
    latencies = []
    false_alerts = 0
    for g in known:
        if g['id'] not in truth.get('reminder_target_ids', []):
            continue
        readable = g.get('first_readable', g['frames'][0]['source_ts'])
        alerts = [a for a in data.get('alerts', []) if entity_match(a, g)]
        hud = [a['hud_source_ts'] for a in alerts if a.get('hud_source_ts') is not None]
        delay = min(hud) - readable if hud else None
        if delay is not None:
            latencies.append(delay)
        targets.append(dict(id=g['id'], canonical_name=g['canonical_name'], category=g['category'], first_visible=g['frames'][0]['source_ts'], first_readable=readable, hud_source_ts=min(hud) if hud else None, readable_to_hud_s=delay, visible_to_hud_s=min(hud) - g['frames'][0]['source_ts'] if hud else None, alerted=bool(alerts), reminded=bool(hud), slo_pass=delay is not None and 0 <= delay <= 3))
    for a in data.get('alerts', []):
        if not any((entity_match(a, g) for g in known)):
            false_alerts += 1
    qa = data.get('qa', [])
    return dict(truth_status=truth['status'], truth_confirmed=truth['confirmed_by_user'], legacy=legacy, perception=dict(covered=sum((c['covered'] for c in coverage.values())), denominator=len(objects), coverage=sum((c['covered'] for c in coverage.values())) / len(objects) if objects else None, fragmentation=statistics.mean((c['track_count'] for c in coverage.values() if c['covered'])) if not legacy and any((c['covered'] for c in coverage.values())) else None, per_object=coverage), understanding=dict(verified_entities=len(classified), known_name_category_correct=correct, accuracy_on_verified=correct / len(classified) if classified else None, gpu_calls=data.get('gpu_calls'), gpu_requests=data.get('gpu_requests'), gpu_seconds=data.get('gpu_seconds')), memory=dict(entity_count=len(entities), known_truth_count=len(known), missing=[g['id'] for g in known if not matched[g['id']]], duplicate_count=sum((max(0, len(v) - 1) for v in matched.values())), unmatched_count=sum((not any((e in v for v in matched.values())) for e in entities))), reminders=dict(targets=targets, readable_to_hud=stats(latencies), false_positive=false_alerts, missing_target_reminders=sum((not t['reminded'] for t in targets if t['id'] in truth.get('reminder_target_ids', []))), target_slo_pass=all((t['slo_pass'] for t in targets)) if targets and data.get('native_hud', True) else None), qa=dict(n=len(qa), correct=sum((bool(q.get('correct')) for q in qa)), accuracy=sum((bool(q.get('correct')) for q in qa)) / len(qa) if qa else None, details=qa), notes=data.get('notes', []))

def main():
    p = argparse.ArgumentParser()
    p.add_argument('runs', nargs='+', type=Path)
    p.add_argument('--truth', type=Path, default=ROOT / 'eval/ground_truth.draft.json')
    p.add_argument('--out', type=Path, default=ROOT / 'runtime/refactor/eval')
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    truth = json.loads(a.truth.read_text())
    rows = []
    for run in a.runs:
        r = evaluate(load_run(run), truth)
        (a.out / (run.name + '.json')).write_text(json.dumps(r, ensure_ascii=False, indent=2))
        targets = {t['id']: t for t in r['reminders']['targets']}
        rows.append(f"| {run.name} | {(str(round(100 * r['perception']['coverage'], 1)) + '%' if r['perception']['coverage'] is not None else 'N/A')} | {r['perception']['fragmentation']} | {r['understanding']['gpu_calls']} | {r['understanding']['gpu_seconds']:.2f} | {sum((t['reminded'] for t in targets.values()))} | {r['reminders']['target_slo_pass']} | {r['reminders']['false_positive']} |")
    md = ['# 分层评测（真值状态：' + truth['status'] + '）', '', '碎片率只对有真实 track_id 的运行计算。旧系统实体数为 verified 观测数，不代表已去重实体。未提醒的目标按 SLO 失败处理，不能从延迟统计中隐藏。', '', '| 运行 | 空间覆盖 | 碎片率 | GPU predict 数 | GPU 秒 | 提醒目标数 | 目标SLO通过 | 误报 |', '|---|---:|---:|---:|---:|---|---|---:|', *rows]
    (a.out / 'comparison.md').write_text('\n'.join(md) + '\n')
    print('\n'.join(md))
if __name__ == '__main__':
    main()
