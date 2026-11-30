"""Cached full-board OCR and CPU splits only. No inference."""
import json
import sys
import io
from pathlib import Path
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.perception.icon_split import split_icons, vlm_text_boxes
from assistant.perception.crops import crop_job
folder = ROOT / 'runtime/icon-split/offline'
folder.mkdir(parents=True, exist_ok=True)
regions = json.load(open(ROOT / 'runtime/board-icon/offline/regions.json'))
readings = json.load(open(ROOT / 'runtime/board-icon/diagnostic-retry/crop-results.json'))['readings']
tracks = {t['track_id']: t for t in json.load(open(ROOT / 'runtime/slow15-fix/repaired/evaluation-export.json'))['tracks']}
manifest = []
for region in regions:
    tid = region['track_id']
    view = region['view']
    job = crop_job(tracks[tid], view)
    image = Image.open(io.BytesIO(job['jpeg']))
    raw = next((a['raw'] for a in readings if a['track_id'] == tid and a['role'] == 'ocr'))
    texts = vlm_text_boxes(raw, *image.size)
    sx = image.width / job['source_crop_size'][0]
    sy = image.height / job['source_crop_size'][1]
    origin = job['crop_box']
    scale = job['source_size'][0] / 960

    def transform(b):
        return [(v * scale - origin[i % 2]) * (sx if i % 2 == 0 else sy) for i, v in enumerate(b)]
    for member in region['board_members']:
        for v in tracks[member]['views']:
            if v['frame_id'] == view['frame_id']:
                texts.extend((dict(a, box=transform(a['box'])) for a in v.get('parts', [])))
    board = transform(view['box'])
    result = split_icons(job['jpeg'], texts, board)
    crops = []
    for i, c in enumerate(result.pop('candidates')):
        path = folder / f'{tid}-icon-{i}.jpg'
        path.write_bytes(c.pop('jpeg'))
        crops.append(dict(c, path=str(path)))
    debug = image.copy()
    draw = ImageDraw.Draw(debug)
    for b in result['masked_boxes']:
        draw.rectangle(b, outline='red', width=2)
    for c in crops:
        draw.rectangle(c['box'], outline='lime', width=2)
    debug.save(folder / f'{tid}-debug.jpg')
    manifest.append(dict(track_id=tid, candidates=crops, **result, text_boxes=texts))
(folder / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
thumbs = []
for m in manifest:
    for c in m['candidates']:
        im = Image.open(c['path']).convert('RGB')
        im.thumbnail((260, 140))
        tile = Image.new('RGB', (280, 170), '#444444')
        tile.paste(im, (10, 22))
        ImageDraw.Draw(tile).text((5, 4), Path(c['path']).stem, fill='white')
        thumbs.append(tile)
canvas = Image.new('RGB', (840, 170 * ((len(thumbs) + 2) // 3)), '#222222')
for i, im in enumerate(thumbs):
    canvas.paste(im, (i % 3 * 280, i // 3 * 170))
canvas.save(folder / 'contact.jpg')
print([(m['track_id'], len(m['candidates'])) for m in manifest])
