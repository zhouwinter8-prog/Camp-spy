from assistant.config import CONFIG
'Generic directional-board admission, causal region grouping and evidence facets.'
import copy
import json
import math
import re
import statistics
from PIL import Image, ImageDraw, ImageFilter
from assistant.perception.tracking import area, union
from assistant.understanding.text_classifier import TAXONOMY

def icon_categories(intents):
    result = []
    for intent in intents:
        rule = intent['rule']
        rule = json.loads(rule) if isinstance(rule, str) else rule
        result.extend((c for c in rule.get('categories', []) if TAXONOMY.get(c, {}).get('queries') or TAXONOMY.get(c, {}).get('icon')))
    return list(dict.fromkeys(result))

def board_candidate(track, classification=None):
    if track.get('kind') != 'text' or not track.get('views'):
        return False
    category = (classification or {}).get('category', '')
    if TAXONOMY.get(category, {}).get('directional'):
        return True
    view = track['views'][-1]
    text = view.get('text', '')
    b = view['box']
    w, h = (b[2] - b[0], b[3] - b[1])
    if re.search('[↑↓←→↗↖↘↙]|(?:向左|向右|直行|入口|出口|方向|区)|(?:\bP\b)', text):
        return True
    if re.search('(?:[A-Z]\\s*\\d\\s*){2,}', text, re.I):
        return True
    locations = re.findall('[^\\s]{1,12}(?:广场|中心站|停车场|车站|路口|大厦|入口)', text)
    return len(locations) >= 2 or (w >= h * 4 and len(text.split()) >= 2 and (len(view.get('parts', [])) >= 2))

def velocity(track):
    a = track.get('views', [])[-3:]
    values = [[(z['box'][k] + z['box'][k + 2] - b['box'][k] - b['box'][k + 2]) / 2 / (z['source_ts'] - b['source_ts']) for k in (0, 1)] for b, z in zip(a, a[1:]) if z['source_ts'] > b['source_ts']]
    return [statistics.median((v[k] for v in values)) for k in (0, 1)] if values else None

def adjacent(a, b, ta, tb):
    ah = a[3] - a[1]
    bh = b[3] - b[1]
    if abs((a[1] + a[3] - b[1] - b[3]) / 2) > 0.8 * max(ah, bh):
        return False
    if max(ah, bh) > min(ah, bh) * 2.8:
        return False
    gap = max(0, max(a[0], b[0]) - min(a[2], b[2]))
    if gap > max(ah, bh) * 8:
        return False
    va, vb = (velocity(ta), velocity(tb))
    return not (va and vb) or math.dist(va, vb) <= max(20.0, max(ah, bh) * 2)

def plate_bounds(image, box):
    """Extend over connected dark sign material; fail closed on ambiguous background."""
    image = image.convert('L')
    w, h = (box[2] - box[0], box[3] - box[1])
    if w < 2 * h:
        return list(box)
    roi = [int(max(0, box[0] - max(w * 2, h * 12))), int(max(0, box[1] - h)), int(min(image.width, box[2] + max(w * 2, h * 12))), int(min(image.height, box[3] + h))]
    patch = image.crop(tuple(roi))
    seed = [int(box[0] - roi[0]), int(box[1] - roi[1]), int(box[2] - roi[0]), int(box[3] - roi[1])]
    histogram = patch.crop(tuple(seed)).histogram()
    n = sum(histogram)

    def quantile(q):
        total = 0
        for i, count in enumerate(histogram):
            total += count
            if total >= n * q:
                return i
        return 255
    low, high = (quantile(0.2), quantile(0.8))
    if high - low < 18:
        return list(box)
    threshold = min(135, low + (high - low) * 0.4)
    mask = patch.point(lambda p: 255 if p < threshold else 0).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    pixels = mask.load()
    point = None
    for y in range(max(0, seed[1]), min(mask.height, seed[3])):
        for x in range(max(0, seed[0]), min(mask.width, seed[2])):
            if pixels[x, y] == 255:
                point = (x, y)
                break
        if point:
            break
    if point is None:
        return list(box)
    ImageDraw.floodfill(mask, point, 128)
    component = mask.point(lambda p: 255 if p == 128 else 0)
    bounds = component.getbbox()
    if not bounds:
        return list(box)
    candidate = [bounds[0] + roi[0], bounds[1] + roi[1], bounds[2] + roi[0], bounds[3] + roi[1]]
    if candidate[3] - candidate[1] > h * 3 or candidate[2] - candidate[0] > max(w * 4, h * 12) or area(candidate) < area(box) * 0.7:
        return list(box)
    return union([box, candidate])

def board_view(track, view, tracks):
    result = copy.deepcopy(view)
    box = list(view['box'])
    members = [track['track_id']]
    track = dict(track, views=[v for v in track['views'] if v['source_ts'] <= view['source_ts']])
    for other in tracks.values():
        if other.get('kind') != 'text' or other['track_id'] == track['track_id']:
            continue
        candidates = [v for v in other.get('views', []) if v['frame_id'] == view['frame_id']]
        if not candidates:
            continue
        v = candidates[-1]
        history = dict(other, views=[v for v in other['views'] if v['source_ts'] <= view['source_ts']])
        if adjacent(box, v['box'], track, history):
            box = union([box, v['box']])
            members.append(other['track_id'])
    with Image.open(view['frame_path']) as im:
        box = plate_bounds(im, box)
    result.update(box=box, board_members=members, board_region=True)
    return result

def board_identity(track, view, tracks):
    members = [track.get('entity_id', track['track_id'])]
    for tid in view.get('board_members', []):
        other = tracks.get(tid, {})
        members.append(other.get('entity_id', tid))
    return min(members)

def icon_upgrade(previous, view):
    return previous is None or area(view['box']) >= previous['area'] * CONFIG['icons']['upgrade_ratio'] or view.get('sharpness', 0) >= previous['sharpness'] * CONFIG['icons']['upgrade_ratio']

class BoardPolicy:
    """One icon reading per physical region; a substantial better view may retry."""

    def __init__(self, max_gap=5.0):
        self.regions = {}
        self.asked = {}
        self.max_gap = max_gap

    def prepare(self, track, view, tracks, classification=None, enabled=True):
        if not enabled or not board_candidate(track, classification):
            return (view, None, False)
        v = board_view(track, view, tracks)
        identity = board_identity(track, v, tracks)
        box = v['box']
        ts = v['source_ts']
        members = set(v['board_members'])
        candidates = []
        from assistant.perception.tracking import iou
        for bid, old in self.regions.items():
            if not 0 <= ts - old['ts'] <= self.max_gap:
                continue
            b = old['box']
            motion = old.get('velocity') or (0, 0)
            dt = ts - old['ts']
            pred = [x + motion[k % 2] * dt for k, x in enumerate(b)]
            dx = abs((box[0] + box[2] - pred[0] - pred[2]) / 2)
            dy = abs((box[1] + box[3] - pred[1] - pred[3]) / 2)
            if members.intersection(old['members']) or iou(pred, box) > 0.12 or (dx < max(box[2] - box[0], b[2] - b[0]) * 0.4 and dy < max(box[3] - box[1], b[3] - b[1]) * 2):
                candidates.append((iou(pred, box), bid))
        if candidates:
            identity = max(candidates)[1]
        old = self.regions.get(identity, {})
        self.regions[identity] = dict(box=box, ts=ts, members=members | set(old.get('members', [])), velocity=velocity(dict(track, views=[a for a in track['views'] if a['source_ts'] <= ts])))
        v['board_id'] = identity
        return (v, identity, icon_upgrade(self.asked.get(identity), v))

    def commit(self, identity, view):
        self.asked[identity] = dict(area=area(view['box']), sharpness=max(1, view.get('sharpness', 0)))
