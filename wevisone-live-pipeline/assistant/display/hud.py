from assistant.config import CONFIG
'Native presentation state. Old boxes never attach to a newer moving view.'
import json
from assistant.perception.tracking import text_similarity

def crop_focus(view):
    width, height = view.get('original_size', (960, 540)) if view.get('original_path') else (960, 540)
    b = view['box'] if view.get('coordinate_space')=='original' else [x * width / 960 if i % 2 == 0 else x * height / 540 for i, x in enumerate(view['box'])]
    w, h = (b[2] - b[0], b[3] - b[1])
    crop = [round(max(0, b[0] - max(12, w * 0.2))), round(max(0, b[1] - max(12, h * 0.3))), round(min(width, b[2] + max(12, w * 0.2))), round(min(height, b[3] + max(24, h * 0.7)))]
    return [max(0, min(1, (x - crop[i % 2]) / max(1, crop[2 + i % 2] - crop[i % 2]))) for i, x in enumerate(b)]

def overlay_state(tracks, precise, hint_records, intents, source_ts, max_age=CONFIG['decision']['hud_max_age_s'], decision_source_ts=None):
    highlights = []
    tasks = []
    records = list(hint_records)
    clock=source_ts if decision_source_ts is None else decision_source_ts
    for intent in intents:
        if intent.get('status','pending') not in {'pending','fulfilled'}:
            continue
        matches = [r for r in records if r['intent_id'] == intent['id']]
        confirmed = [r for r in matches if r['outcome'] == 'confirmed']
        pending = [r for r in matches if r['outcome'] == 'pending']
        name = json.loads(intent['rule']).get('canonical_contains') if isinstance(intent['rule'], str) else intent['rule'].get('canonical_contains')
        task = dict(id=intent['id'], label=name or intent['kind'], status='已完成' if intent.get('status')=='fulfilled' and not confirmed else '已找到' if confirmed else '已暂停' if intent.get('paused') else '待确认' if pending else '寻找中', confirmed=bool(confirmed))
        if confirmed:
            latest = max(confirmed, key=lambda r: r.get('resolved_at', r['created']))
            entity = precise.get(latest.get('entity_id'), precise.get(latest['track_id'], {}))
            task.update(name=latest.get('coarse_text') or entity.get('canonical_name', ''), source_ts=latest['source_ts'])
        tasks.append(task)
    for tid, track in tracks.items():
        if not 0<=clock-source_ts<=max_age:
            continue
        if not track.get('views'):
            continue
        view = track['views'][-1]
        eligible = [v for v in track['views'] if abs(source_ts-v['source_ts'])<1e-6]
        if not eligible:
            continue
        view = eligible[-1]
        related = [r for r in records if clock>=r.get('created_source',r['source_ts']) and source_ts>=r['source_ts'] and (not r.get('historical') or 'created_source' in r) and (r.get('entity_id', r['track_id']) == track.get('entity_id', tid) or (r.get('board_id') and r.get('board_id') == track.get('board_id'))) and r['outcome'] in ('confirmed', 'pending')]
        if not related:
            continue
        confirmed = any((r['outcome'] == 'confirmed' for r in related))
        record = next((r for r in related if r['outcome'] == 'confirmed'), related[-1])
        entity = precise.get(record.get('entity_id'), precise.get(track.get('entity_id', tid), precise.get(tid, {})))
        label = (record.get('coarse_text') or entity.get('canonical_name', '')) if confirmed else related[-1].get('coarse_text', '候选')
        if track.get('kind')=='text' and record.get('coarse_text') and view.get('text'):
            if text_similarity(view['text'],record['coarse_text'])<CONFIG['perception']['coarse_similarity']:
                continue
        from assistant.perception.geometry import hud_box
        box=view['box']
        if track.get('kind')=='text' and view.get('parts'):
            # A grouped OCR region can grow across a neighboring advertisement.
            # Frame only the constituent reading that supports this identity.
            supported=[p for p in view['parts'] if text_similarity(p.get('text',''),label)>=CONFIG['perception']['coarse_similarity']]
            if not supported:continue
            part=max(supported,key=lambda p:(text_similarity(p.get('text',''),label),p.get('confidence',0)))
            box=part['box']
        if view.get('coordinate_space')=='original':box=hud_box(box,view['original_size'])
        highlights.append(dict(coordinate_space='hud' if view.get('coordinate_space')=='original' else 'legacy',track_id=tid, box=box, source_ts=view['source_ts'], stage='confirm' if confirmed else 'hint', label=label, age_s=source_ts - view['source_ts']))
    highlights.sort(key=lambda h: (h['stage'] != 'confirm', h['age_s']))
    return dict(highlights=highlights[:3], tasks=tasks, coordinate_space='hud' if all(h.get('coordinate_space')=='hud' for h in highlights) else 'legacy')
