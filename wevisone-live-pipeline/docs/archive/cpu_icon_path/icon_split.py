from assistant.config import CONFIG
'CPU-only non-text high-contrast sign components, no category/scene priors.'
import io
import math
import re
import statistics
from PIL import Image

def credible_text(row):
    box = row['box']
    text = re.sub('\\s', '', row.get('text', ''))
    return bool(text) and row.get('confidence', 1) >= 0.85 and (box[2] - box[0] <= max(1, len(text)) * (box[3] - box[1]) * 1.6)

def vlm_text_boxes(raw, width, height):
    return [dict(text=m[0], box=[int(n) * s / 1000 for n, s in zip(m[1:], (width, height, width, height))], confidence=1.0) for m in re.findall('<ref>(.*?)</ref><box><(\\d+)><(\\d+)><(\\d+)><(\\d+)>', raw)]

def split_icons(jpeg, texts=(), board_box=None, max_candidates=CONFIG['icons']['split_max_candidates']):
    """All boxes in JPEG pixels. Mask text for search; return unmasked evidence crops."""
    image = Image.open(io.BytesIO(jpeg)).convert('RGB')
    gray = image.convert('L')
    width, height = image.size
    board = [max(0, math.floor(board_box[0])), max(0, math.floor(board_box[1])), min(width, math.ceil(board_box[2])), min(height, math.ceil(board_box[3]))] if board_box else [0, 0, width, height]
    x0, y0, x1, y1 = board
    bw, bh = (x1 - x0, y1 - y0)
    if min(bw, bh) < 3:
        return dict(candidates=[], components=[], masked_boxes=[])
    pixels = gray.load()
    mask = set()
    masked = []
    for row in texts:
        if credible_text(row):
            a, b, c, d = row['box']
            pad = max(1, (d - b) * 0.06)
            masked.append([a - pad, b - pad, c + pad, d + pad])
    for y in range(y0, y1):
        values = [pixels[x, y] for x in range(x0, x1)]
        bg = statistics.median(values)
        threshold = max(28, statistics.median((abs(v - bg) for v in values)) * 2.5)
        for x in range(x0, x1):
            if abs(pixels[x, y] - bg) < threshold:
                continue
            if any((a <= x <= c and b <= y <= d for a, b, c, d in masked)):
                continue
            mask.add((x, y))
    components = []
    while mask:
        seed = mask.pop()
        stack = [seed]
        left = right = seed[0]
        top = bottom = seed[1]
        count = 0
        while stack:
            x, y = stack.pop()
            count += 1
            left = min(left, x)
            right = max(right, x)
            top = min(top, y)
            bottom = max(bottom, y)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
                q = (x + dx, y + dy)
                if q in mask:
                    mask.remove(q)
                    stack.append(q)
        w, h = (right - left + 1, bottom - top + 1)
        if count >= max(4, bh * bh * 0.002) and 0.12 * bh <= h <= 0.9 * bh and (0.035 * bh <= w <= 1.6 * bh) and (0.08 <= w / h <= 3) and (count / (w * h) >= 0.12):
            components.append(dict(box=[left, top, right + 1, bottom + 1], pixels=count))
    groups = []
    for c in sorted(components, key=lambda c: c['box'][0]):
        b = c['box']
        joined = False
        for g in groups:
            a = g['box']
            gap = max(0, max(a[0], b[0]) - min(a[2], b[2]))
            cy = abs((a[1] + a[3] - b[1] - b[3]) / 2)
            if gap <= bh * 0.22 and cy <= bh * 0.3 and (max(a[2], b[2]) - min(a[0], b[0]) <= bh * 2.7):
                g['box'] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                g['pixels'] += c['pixels']
                joined = True
                break
        if not joined:
            groups.append(dict(c))
    groups.sort(key=lambda g: (g['box'][3] - g['box'][1]) * math.sqrt(g['pixels']), reverse=True)
    candidates = []
    for g in groups[:max_candidates]:
        a, b, c, d = g['box']
        pad = max(2, (d - b) * 0.18)
        box = [max(x0, int(a - pad)), max(y0, int(b - pad)), min(x1, math.ceil(c + pad)), min(y1, math.ceil(d + pad))]
        crop = image.crop(box)
        scale = min(4, 360 / max(crop.size))
        crop = crop.resize((max(1, round(crop.width * scale)), max(1, round(crop.height * scale))))
        out = io.BytesIO()
        crop.save(out, 'JPEG', quality=92)
        candidates.append(dict(box=box, jpeg=out.getvalue(), pixels=g['pixels']))
    return dict(candidates=candidates, components=components, masked_boxes=masked, board_box=board)

def job_geometry(job, view, tracks):
    """Transform causal PP-OCR boxes from normalized camera coordinates to crop pixels."""
    sx = job['crop_size'][0] / job['source_crop_size'][0]
    sy = job['crop_size'][1] / job['source_crop_size'][1]
    origin = job['crop_box']
    scale = job['source_size'][0] / 960

    def transform(box):
        return [(v * scale - origin[i % 2]) * (sx if i % 2 == 0 else sy) for i, v in enumerate(box)]
    rows = []
    for tid in view.get('board_members', []):
        for v in tracks.get(tid, {}).get('views', []):
            if v['frame_id'] == view['frame_id']:
                rows.extend((dict(r, box=transform(r['box'])) for r in v.get('parts', [])))
    return dict(text_boxes=rows, board_crop_box=transform(view['box']))
