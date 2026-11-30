"""Keyword-free, frame-complete text/object tracks. No clip times or brands."""
import json
import math
import re
import statistics
import unicodedata
from collections import Counter
from pathlib import Path
from PIL import Image, ImageFilter, ImageStat

def normalize(s):
    return re.sub('[^\\w\\u4e00-\\u9fff]', '', unicodedata.normalize('NFKC', s).lower())

def edit_distance(a, b):
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            row.append(min(row[-1] + 1, previous[j] + 1, previous[j - 1] + (x != y)))
        previous = row
    return previous[-1]

def text_similarity(a, b):
    a, b = (normalize(a), normalize(b))
    if not a or not b:
        return 0.0
    literal = 1 - edit_distance(a, b) / max(len(a), len(b))
    common = sum((Counter(a) & Counter(b)).values()) / min(len(a), len(b))
    return max(literal, common * 0.85 if min(len(a), len(b)) >= 2 else literal)

def area(b):
    return max(0, b[2] - b[0]) * max(0, b[3] - b[1])

def union(boxes):
    return [min((b[0] for b in boxes)), min((b[1] for b in boxes)), max((b[2] for b in boxes)), max((b[3] for b in boxes))]

def iou(a, b):
    inter = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return inter / max(1, area(a) + area(b) - inter)

def linked(a, b):
    aw, ah = (a[2] - a[0], a[3] - a[1])
    bw, bh = (b[2] - b[0], b[3] - b[1])
    xc = abs((a[0] + a[2] - b[0] - b[2]) / 2)
    yc = abs((a[1] + a[3] - b[1] - b[3]) / 2)
    xover = max(0, min(a[2], b[2]) - max(a[0], b[0])) / max(1, min(aw, bw))
    horizontal = yc < max(ah, bh) * 0.65 and max(0, max(a[0], b[0]) - min(a[2], b[2])) < max(ah, bh) * 1.7
    vertical = xover > 0.4 and yc < (ah + bh) * 1.15 and (max(aw, bw) / max(1, min(aw, bw)) < 5)
    return horizontal or vertical

def group_detections(rows):
    groups = []
    for row in rows:
        if not row.get('text') or area(row['box']) <= 0:
            continue
        linked_groups = [g for g in groups if any((linked(o['box'], row['box']) for o in g))]
        merged = [row] + [o for g in linked_groups for o in g]
        bounds = union([o['box'] for o in merged])
        if area(bounds) > 960 * 540 * 0.4:
            linked_groups = []
            merged = [row]
        for g in linked_groups:
            groups.remove(g)
        groups.append(merged)
    result = []
    for g in groups:
        g.sort(key=lambda o: (round(o['box'][1] / 20), o['box'][0]))
        result.append(dict(kind='text', box=union([o['box'] for o in g]), text=' '.join((o['text'] for o in g)), confidence=sum((o['confidence'] * area(o['box']) for o in g)) / max(1, sum((area(o['box']) for o in g))), parts=g))
    return result

class Tracker:

    def __init__(self, max_gap=5.0, event=None):
        self.tracks = {}
        self.next_id = 1
        self.max_gap = max_gap
        self.event = event or (lambda *args: None)

    def update(self, frame, rows, objects=()):
        ts = frame['source_ts']
        image = Image.open(frame['frame_path']).convert('RGB')
        detections = group_detections(rows) + list(objects)
        active = [t for t in self.tracks.values() if t['status'] == 'active' and ts - t['t_last'] <= self.max_gap]
        pairs = []
        for i, d in enumerate(detections):
            b = d['box']
            cx = (b[0] + b[2]) / 2
            cy = (b[1] + b[3]) / 2
            for t in active:
                if t['kind'] != d['kind']:
                    continue
                views = t['views']
                old = views[-1]['box']
                pred = old[:]
                if len(views) > 1:
                    dt = max(0.5, views[-1]['source_ts'] - views[-2]['source_ts'])
                    factor = min(2, (ts - views[-1]['source_ts']) / dt)
                    pred = [x + (x - y) * factor for x, y in zip(old, views[-2]['box'])]
                proximity = math.hypot(cx - (pred[0] + pred[2]) / 2, cy - (pred[1] + pred[3]) / 2)
                limit = 65 + math.sqrt(area(b)) * 0.8
                lexical = max((text_similarity(d.get('text', ''), o['text']) for o in t['texts'])) if d['kind'] == 'text' else float(d.get('query') == t.get('query'))
                spatial = iou(pred, b)
                ratio = area(b) / max(1, area(old))
                if proximity < limit and 0.12 < ratio < 8 and (lexical >= 0.42 and (spatial > 0.02 or proximity < limit * 0.55) or spatial > 0.55):
                    pairs.append((0.6 * lexical + 0.4 * spatial - proximity / limit * 0.1, i, t['track_id']))
        assigned = {}
        used = set()
        for score, i, tid in sorted(pairs, reverse=True):
            if i not in assigned and tid not in used:
                assigned[i] = tid
                used.add(tid)
        emitted = []
        for i, d in enumerate(detections):
            tid = assigned.get(i)
            new = tid is None
            if new:
                tid = f't{self.next_id:05d}'
                self.next_id += 1
                self.tracks[tid] = dict(track_id=tid, kind=d['kind'], query=d.get('query'), t_first=ts, t_last=ts, views=[], texts=[], best_view=None, first_readable=None, status='active', understanding='ununderstood')
            t = self.tracks[tid]
            b = [max(0, min(v, 960 if j % 2 == 0 else 540)) for j, v in enumerate(d['box'])]
            if area(b) < 1:
                continue
            crop = image.crop(tuple(b)).convert('L')
            crop.thumbnail((240, 120))
            sharpness = ImageStat.Stat(crop.filter(ImageFilter.FIND_EDGES)).var[0]
            quality = area(b) * (sharpness / (sharpness + 200)) * max(0.01, d['confidence'])
            view = dict(frame_id=frame['frame_id'], source_ts=ts, box=b, confidence=d['confidence'], sharpness=sharpness, quality=quality, frame_path=str(frame['frame_path']), text=d.get('text', ''), parts=d.get('parts', []))
            t['views'].append(view)
            t['t_last'] = ts
            text = d.get('text', d.get('query', ''))
            existing = next((o for o in t['texts'] if o['text'] == text), None)
            if existing:
                existing['count'] += 1
                existing['confidence'] = max(existing['confidence'], d['confidence'])
            else:
                t['texts'].append(dict(text=text, confidence=d['confidence'], count=1))
            better = t['best_view'] is None or quality > t['best_view']['quality']
            if better:
                t['best_view'] = view.copy()
            readable = d['confidence'] >= 0.55 and area(b) >= 180 and (sharpness >= 12) and (d['kind'] == 'object' or len(normalize(text)) >= 2)
            first = t['first_readable'] is None and readable
            if first:
                t['first_readable'] = ts
                t['first_readable_view'] = view.copy()
            kind = 'track_started' if new else 'track_updated'
            payload = dict(track_id=tid, source_ts=ts, best_improved=better, first_readable=first, view=view)
            self.event(kind, payload)
            emitted.append((kind, t, payload))
        for t in self.tracks.values():
            if t['status'] == 'active' and ts - t['t_last'] > self.max_gap:
                t['status'] = 'ended'
                payload = dict(track_id=t['track_id'], source_ts=ts)
                self.event('track_ended', payload)
                emitted.append(('track_ended', t, payload))
        return emitted

    def finish(self):
        for t in self.tracks.values():
            if t['status'] == 'active':
                t['status'] = 'ended'
                self.event('track_ended', dict(track_id=t['track_id'], source_ts=t['t_last']))

    def export(self):
        return list(self.tracks.values())

def arrival_statistics(tracks, duration=40):
    readable = [t['first_readable'] for t in tracks if t['first_readable'] is not None]
    buckets = Counter((int(t) for t in readable))
    all_buckets = Counter((int(t['t_first']) for t in tracks))
    return dict(all_new_tracks=len(tracks), all_mean_per_s=len(tracks) / duration, all_peak_1s=max(all_buckets.values(), default=0), readable_new_tracks=len(readable), readable_mean_per_s=len(readable) / duration, readable_peak_1s=max(buckets.values(), default=0), readable_peak_5s=max((sum((s <= t < s + 5 for t in readable)) / 5 for s in range(int(duration))), default=0), readable_arrivals_per_second=dict(sorted(buckets.items())))

def replay(cache, dest):
    tracker = Tracker()
    for frame in cache:
        tracker.update(frame, frame['result']['texts'])
    tracker.finish()
    data = dict(tracks=tracker.export(), arrival=arrival_statistics(tracker.export()), gpu_calls=0, gpu_requests=0, gpu_seconds=0, entities=[], alerts=[], qa=[])
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / 'evaluation-export.json').write_text(json.dumps(data, ensure_ascii=False, indent=2))
    print(json.dumps(data['arrival'], indent=2))
    return data
if __name__ == '__main__':
    import sys
    replay(json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2]))
