"""One bounded cached-text co-location benchmark, before live integration."""
import json
import os
import signal
import time
import sys
from pathlib import Path
import modal
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
image = None
if modal.is_local():
    from modal_app import image as base_image
    from assistant.cloud.budget import budget
    from assistant.understanding.text_classifier import TEXT_MODEL, TEXT_REV
    image = base_image.add_local_file(str(ROOT / 'text_classifier.py'), '/opt/text_classifier.py', copy=True).add_local_file(str(ROOT / 'taxonomy.json'), '/opt/taxonomy.json', copy=True).run_commands('HF_HUB_DISABLE_XET=1 timeout 180 python -c "from huggingface_hub import snapshot_download; snapshot_download(\'' + TEXT_MODEL + "',revision='" + TEXT_REV + '\',local_dir=\'/opt/text-model\',allow_patterns=[\'*.json\',\'*.safetensors\',\'*.txt\',\'*.model\',\'LICENSE\'])"')
app = modal.App('irisview-role-benchmark')

@app.cls(image=image, gpu='A10G', cpu=2, memory=16384, timeout=120, max_containers=1, retries=0, scaledown_window=5)
class Roles:

    @modal.enter()
    def load(self):
        sys.path.insert(0, '/opt/wevisone')
        sys.path.insert(0, '/opt')
        import torch
        from wevisone_vl import WeVisOneVL
        from assistant.understanding.text_classifier import TextClassifier
        self.vision = WeVisOneVL('/opt/model', backend='transformers', device='cuda:0', dtype='bfloat16')
        self.text = TextClassifier()

    @modal.method()
    def benchmark(self, texts):
        import torch
        results = self.text.classify(texts)
        cached = self.text.classify(texts)
        return dict(classification=results, cached=cached, memory=dict(allocated_gb=torch.cuda.memory_allocated() / 2 ** 30, peak_gb=torch.cuda.max_memory_allocated() / 2 ** 30, total_gb=torch.cuda.get_device_properties(0).total_memory / 2 ** 30))
if __name__ == '__main__':
    folder = ROOT / ('runtime/refactor2/' + (sys.argv[1] if len(sys.argv) > 1 else 'text-benchmark'))
    if (folder / 'started.json').exists():
        raise RuntimeError('already run')
    budget(folder, 'R1 cached text classification + co-resident models', [60, 260], ['24 dev cached texts once', 'first error or OOM', '295s total wall'], cost=[0.02, 0.1], model=TEXT_MODEL, revision=TEXT_REV)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('295s wall')))
    signal.alarm(295)
    (folder / 'started.json').write_text(json.dumps(dict(at=time.time())))
    items = json.loads((ROOT / 'eval/text_classification.draft.json').read_text())['items']
    os.chdir(ROOT.parent)
    with app.run():
        (folder / 'app.json').write_text(json.dumps(dict(app_id=app.app_id)))
        r = Roles().benchmark.remote([i['text'] for i in items])
        r['items'] = items
        (folder / 'results.json').write_text(json.dumps(r, ensure_ascii=False, indent=2))
        print(json.dumps(r, ensure_ascii=False), flush=True)
    signal.alarm(0)
