from assistant.config import ROOT, CONFIG
"""Bounded ephemeral inference process; stdin/stdout protocol, no public endpoint."""
import base64
import json
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modal
MODEL_REV = '6b44a45873b4bbc7dca383922504430dc60eca23'
SOURCE_REV = '9a6bcd85404505df0d05cfb5d97512ccacf35dee'
image = None
if modal.is_local():
    from assistant.cloud.role_image import image
# Explicit image packages avoid Modal's /root auto-source shadowing /opt.
app = modal.App('irisview-live-inference', include_source=False)

@app.cls(image=image, gpu=CONFIG['models']['gpu'], cpu=CONFIG['cloud']['vision_cpu'], memory=CONFIG['cloud']['vision_memory_mb'], timeout=CONFIG['cloud']['vision_call_timeout_s'], retries=0, max_containers=1, scaledown_window=CONFIG['cloud']['scaledown_s'])
class Vision:

    @modal.enter()
    def load(self):
        print('STARTUP vision_container_enter', time.time(), flush=True)
        sys.path.insert(0, '/opt/wevisone')
        from wevisone_vl import WeVisOneVL
        self.engine = WeVisOneVL('/opt/model', backend='transformers', device='cuda:0', dtype='bfloat16')
        sys.path.insert(0, '/opt')
        from assistant.understanding.text_classifier import TextClassifier
        print('STARTUP vision_weights_loaded', time.time(), flush=True)
        self.classifier = TextClassifier()
        print('STARTUP text_weights_loaded', time.time(), flush=True)

    @modal.method()
    def warmup(self):
        return {'model': 'WeVisOne-VL 4B BF16', 'ready_at': time.time()}

    @modal.method()
    def understand_batch(self, jobs):
        sys.path.insert(0, '/opt')
        from assistant.understanding.vision import infer_batch
        return infer_batch(self.engine, jobs, self.classifier)

    @modal.method()
    def gpu_batch(self, jobs, texts):
        from assistant.understanding.vision import gpu_batch
        return gpu_batch(self.engine, jobs, texts, self.classifier)

    @modal.method()
    def classify(self, texts):
        return self.classifier.classify(texts)

    @modal.method()
    def classify_eval(self, texts):
        saved = self.classifier.cache
        self.classifier.cache = {}
        try:
            return self.classifier.classify(texts)
        finally:
            self.classifier.cache = saved

    @modal.method()
    def dialogue(self, payload):
        from assistant.agent.brain import generate
        return generate(self.classifier, payload)

    @modal.method()
    def ground(self,jpeg,queries):
        from assistant.understanding.grounding import ground
        return ground(self.engine,jpeg,queries)

def emit(data):
    print('PIPELINE_JSON ' + json.dumps(data, ensure_ascii=False), flush=True)
cpu_image = modal.Image.debian_slim(python_version='3.12').apt_install('libgl1', 'libglib2.0-0').pip_install('rapidocr_onnxruntime==1.4.4', 'onnxruntime==1.20.1', 'numpy<2', 'opencv-python-headless==4.10.0.84')
from assistant.config import ROOT
if modal.is_local():
    cpu_image = cpu_image.add_local_dir(str(ROOT / 'assistant'), '/opt/assistant', copy=True).add_local_file(str(ROOT / 'config.yaml'), '/opt/config.yaml', copy=True)
cpu_image = cpu_image.env({'PYTHONPATH': '/opt'})

@app.cls(image=cpu_image, cpu=CONFIG['cloud']['cpu_cpu'], memory=CONFIG['cloud']['cpu_memory_mb'], timeout=CONFIG['cloud']['cpu_call_timeout_s'], retries=0, max_containers=1, scaledown_window=CONFIG['cloud']['scaledown_s'])
class Screen:

    @modal.enter()
    def load(self):
        import sys
        sys.path.insert(0, '/opt')
        from assistant.perception.ocr import PPRecognizer
        self.recognizer = PPRecognizer()
        self.recognizer.load()

    @modal.method()
    def warmup(self):
        return {'ready': True}

    @modal.method()
    def scan_many(self, jpegs, seeds=()):
        return self.recognizer.scan_many(jpegs, seeds)

    @modal.method()
    def scan(self, jpeg):
        return self.recognizer.scan(jpeg)
if __name__ == '__main__':
    import os
    import signal
    from concurrent.futures import ThreadPoolExecutor
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('295s worker wall')))
    signal.alarm(CONFIG['budget']['worker_stop_s'])
    os.chdir(Path(__file__).resolve().parents[2])
    emit({'startup': True, 'stage': 'app_initializing', 'at': time.time()})
    with app.run():
        if len(sys.argv) > 1:
            Path(sys.argv[1]).write_text(json.dumps({'app_id': app.app_id, 'started_at': time.time()}))
        engine = Vision()
        screen = Screen()
        with ThreadPoolExecutor(max_workers=2) as pool:
            from concurrent.futures import as_completed
            pending = {}
            for name, method in [('vision', engine.warmup.remote), ('cpu', screen.warmup.remote)]:
                emit({'startup': True, 'stage': name + '_requested', 'at': time.time()})
                pending[pool.submit(method)] = name
            for future in as_completed(pending):
                name = pending[future]
                try:
                    result = future.result()
                except Exception as exc:
                    emit({'error': name + ' warmup: ' + type(exc).__name__ + ': ' + str(exc), 'stage': name + '_failed'})
                    raise
                emit({'startup': True, 'stage': name + '_ready', 'at': time.time(), 'result': result})
            emit({'ready': True, 'ready_at': time.time()})

            def execute(req):
                try:
                    op = req['op']
                    if op == 'scan_many':
                        result = screen.scan_many.remote([base64.b64decode(j) for j in req['jpegs']], [dict(s, jpeg=base64.b64decode(s['jpeg'])) for s in req.get('seeds', [])])
                    elif op == 'understand_batch':
                        jobs = [dict(j, jpeg=base64.b64decode(j['jpeg'])) for j in req['jobs']]
                        result = engine.understand_batch.remote(jobs)
                    elif op == 'gpu_batch':
                        jobs = [dict(j, jpeg=base64.b64decode(j['jpeg'])) for j in req['jobs']]
                        result = engine.gpu_batch.remote(jobs, req['texts'])
                    elif op == 'classify':
                        result = engine.classify.remote(req['texts'])
                    elif op == 'classify_eval':
                        result = engine.classify_eval.remote(req['texts'])
                    elif op == 'dialogue':
                        result = engine.dialogue.remote(req['payload'])
                    elif op == 'ground':
                        result = engine.ground.remote(base64.b64decode(req['jpeg']), req['queries'])
                    else:
                        raise ValueError('unknown operation')
                    emit({'id': req['id'], 'result': result})
                except Exception as exc:
                    emit({'id': req['id'], 'error': str(exc)})
            for line in sys.stdin:
                pool.submit(execute, json.loads(line))
    signal.alarm(0)
