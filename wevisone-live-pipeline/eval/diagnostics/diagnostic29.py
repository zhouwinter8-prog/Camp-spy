"""Single development-frame factorial diagnostic; no production parameter changes."""
import sys
import os
import json
import time
import io
import hashlib
import signal
import asyncio
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))
import modal
image = None
if modal.is_local():
    from assistant.cloud.role_image import image
    from assistant.cloud.budget import budget, billing
app = modal.App('irisview-single-frame-diagnostic')
OLD = '这是什么标识？请用一句话回答。'
NEW = '请抄录可见文字、公共标识图形和箭头方向。只写看见的符号，不推测店铺或场所类别。'

@app.cls(image=image, gpu='A10G', cpu=2, memory=16384, timeout=100, retries=0, max_containers=1, scaledown_window=2)
class Diagnostic:

    @modal.enter()
    def load(self):
        sys.path.insert(0, '/opt/wevisone')
        sys.path.insert(0, '/opt')
        from wevisone_vl import WeVisOneVL
        from assistant.understanding.text_classifier import TextClassifier
        self.engine = WeVisOneVL('/opt/model', backend='transformers', device='cuda:0', dtype='bfloat16')
        self.classifier = TextClassifier()

    @modal.method()
    def run(self, payload):
        from PIL import Image
        from wevisone_vl.visualization import parse_predictions
        results = []
        for job in payload:
            im = Image.open(io.BytesIO(job['jpeg'])).convert('RGB')
            start = time.time()
            kw = dict(task=job['task'], max_new_tokens=128, temperature=0, repetition_penalty=1.05, decode_matting=False)
            if job['task'] == 'referring':
                kw['query'] = 'restroom sign'
            else:
                kw['prompt'] = job['prompt']
            r = self.engine.predict(im, **kw)
            results.append(dict(id=job['id'], size=im.size, prompt=r.prompt, response=r.response, seconds=time.time() - start, parsed=parse_predictions(r.response, *im.size)))
        return results

def main():
    from PIL import Image
    folder = ROOT / 'runtime/diagnostic29-retry'
    if (folder / 'started.json').exists():
        raise RuntimeError('diagnostic already started')
    budget(folder, 'single successful old frame factorial', [60, 180], ['14 maximum model calls', 'first error', 'client240s then app stop', 'remote method100s'], cost=[0.02, 0.08], gpu='one A10G, both BF16 models co-resident')
    source = ROOT.parent / 'agent-v1/agent-v1-restroom-20261107-024351/frames/00058.jpg'
    original = Image.open(source).convert('RGB')
    assert original.size == (1920, 1080)
    b = [647 / 1000 * 1920, 40 / 1000 * 1080, 680 / 1000 * 1920, 76 / 1000 * 1080]
    cb = [1226, 33, 1321, 91]
    jobs = []
    manifest = []

    def add(id, im, task='freeform', prompt=OLD, **factors):
        out = io.BytesIO()
        im.save(out, 'PNG')
        raw = out.getvalue()
        (folder / (id + '.png')).write_bytes(raw)
        jobs.append(dict(id=id, jpeg=raw, task=task, prompt=prompt))
        manifest.append(dict(id=id, size=im.size, sha256=hashlib.sha256(raw).hexdigest(), task=task, prompt=prompt, **factors))
    for scale in [1, 0.5]:
        im = original if scale == 1 else original.resize((960, 540))
        add(f'ground-{scale}', im, task='referring')
        x1, y1, x2, y2 = [x * scale for x in b]
        w = x2 - x1
        h = y2 - y1
        current = (max(0, x1 - max(12, w * 0.2)), max(0, y1 - max(12, h * 0.3)), min(im.width, x2 + max(12, w * 0.2)), min(im.height, y2 + max(24, h * 0.7)))
        for policy, box in [('legacy', [round(x * scale) for x in cb]), ('current', current)]:
            crop = im.crop(tuple(box))
            factor = min(3, 720 / max(crop.size))
            crop = crop.resize((round(crop.width * factor), round(crop.height * factor)))
            for name, prompt in [('old', OLD), ('new', NEW)]:
                add(f'fixed-{scale}-{policy}-{name}', crop, prompt=prompt, resolution=scale, crop_policy=policy, box=box)
    add('historical-second-question', original.crop(tuple(cb)).resize((285, 174)), prompt='图中是什么标识？请用一句话回答。')
    (folder / 'manifest.json').write_text(json.dumps(dict(source=str(source), source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), jobs=manifest), ensure_ascii=False, indent=2))
    (folder / 'started.json').write_text(json.dumps(dict(at=time.time())))
    os.chdir(ROOT.parent)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('client deadline')))
    signal.alarm(240)
    try:
        with app.run():
            (folder / 'app.json').write_text(json.dumps(dict(app_id=app.app_id, at=time.time())))
            v = Diagnostic()
            results = v.run.remote(jobs)
            (folder / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))
            follow = []
            for r, scale in zip([r for r in results if r['id'].startswith('ground-')], [1, 0.5]):
                boxes = [p['coords'] for vs in r['parsed'].values() for p in vs if p['type'] == 'box']
                if not boxes:
                    continue
                im = original if scale == 1 else original.resize((960, 540))
                x1, y1, x2, y2 = boxes[0]
                w = x2 - x1
                h = y2 - y1
                crop = im.crop((max(0, x1 - max(12, w * 0.2)), max(0, y1 - max(12, h * 0.3)), min(im.width, x2 + max(12, w * 0.2)), min(im.height, y2 + max(24, h * 0.7))))
                factor = min(3, 720 / max(crop.size))
                crop = crop.resize((round(crop.width * factor), round(crop.height * factor)))
                out = io.BytesIO()
                crop.save(out, 'PNG')
                (folder / f'actual-ground-{scale}.png').write_bytes(out.getvalue())
                follow.append(dict(id=f'actual-ground-{scale}', jpeg=out.getvalue(), task='freeform', prompt=NEW))
            if follow:
                results += v.run.remote(follow)
                (folder / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))
    finally:
        signal.alarm(0)
        (folder / 'client-finished.json').write_text(json.dumps(dict(at=time.time(), app_id=app.app_id)))
    print(json.dumps(results, ensure_ascii=False, indent=2))
if __name__ == '__main__':
    main()
