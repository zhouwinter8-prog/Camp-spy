from assistant.config import CONFIG
'P2 one bounded benchmark: same first four readable tracks, batch 1 vs 4.'
from pathlib import Path
from PIL import Image
import io
ROOT = Path(__file__).resolve().parent

def crop_job(track, view=None):
    view = view or track['best_view']
    im = Image.open(view['frame_path']).convert('RGB')
    b = view['box']
    w = b[2] - b[0]
    h = b[3] - b[1]
    if view.get('original_path') and view.get('coordinate_space')!='original':
        im = Image.open(view['original_path']).convert('RGB')
        b = [x * im.width / 960 if i % 2 == 0 else x * im.height / 540 for i, x in enumerate(b)]
        w = b[2] - b[0]
        h = b[3] - b[1]
    crop_box = (max(0, b[0] - max(12, w * 0.2)), max(0, b[1] - max(12, h * 0.3)), min(im.width, b[2] + max(12, w * 0.2)), min(im.height, b[3] + max(24, h * 0.7)))
    crop = im.crop(crop_box)
    source_crop_size = crop.size
    source_size = im.size
    factor = min(CONFIG['perception']['crop_max_scale'], CONFIG['perception']['crop_max_size'] / max(crop.size))
    crop = crop.resize((max(1, round(crop.width * factor)), max(1, round(crop.height * factor))))
    out = io.BytesIO()
    crop.save(out, 'JPEG', quality=90)
    return dict(track_id=track['track_id'], kind=track['kind'], jpeg=out.getvalue(), crop_box=list(crop_box), crop_size=list(crop.size), source_crop_size=list(source_crop_size), source_size=list(source_size), board_source_box=b)
