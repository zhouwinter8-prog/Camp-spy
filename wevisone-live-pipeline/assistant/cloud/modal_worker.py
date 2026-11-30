from assistant.config import ROOT, CONFIG
"""Bounded ephemeral inference process; stdin/stdout protocol, no public endpoint."""
import base64
import json
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modal
image = None
if modal.is_local():
    from assistant.cloud.role_image import image
# Explicit image packages avoid Modal's /root auto-source shadowing /opt.
app = modal.App('irisview-live-inference', include_source=False)

weights = modal.Volume.from_name('irisview-model-compare-20261107', create_if_missing=True)

@app.function(image=image, volumes={'/weights': weights}, cpu=1, memory=2048, timeout=300, retries=0)
def prepare_weights():
    from assistant.understanding.qwen import MODEL, REVISION
    path=Path('/weights/qwen-vl')
    if not (path/'.ready').exists():
        from huggingface_hub import snapshot_download
        snapshot_download(MODEL, revision=REVISION, local_dir=str(path), allow_patterns=['*.json','*.safetensors','*.txt','*.model','*.jinja','LICENSE*'])
        (path/'.ready').write_text(REVISION)
        weights.commit()
    return dict(revision=(path/'.ready').read_text(), path=str(path))

@app.cls(volumes={'/weights': weights}, image=image, startup_timeout=180, gpu=CONFIG['models']['gpu'], cpu=CONFIG['cloud']['vision_cpu'], memory=CONFIG['cloud']['vision_memory_mb'], timeout=CONFIG['cloud']['vision_call_timeout_s'], retries=0, max_containers=1, scaledown_window=CONFIG['cloud']['scaledown_s'])
class Vision:

    @modal.enter()
    def load(self):
        print('STARTUP vision_container_enter', time.time(), flush=True)
        from assistant.understanding.qwen import QwenEngine
        from assistant.understanding.text_classifier import TextClassifier
        from assistant.understanding.qwen import MODEL, REVISION
        path = Path('/weights/qwen-vl')
        if not (path / '.ready').exists():
            from huggingface_hub import snapshot_download
            snapshot_download(MODEL, revision=REVISION, local_dir=str(path), allow_patterns=['*.json','*.safetensors','*.txt','*.model','*.jinja','LICENSE*'])
            (path / '.ready').write_text(REVISION)
            weights.commit()
        self.engine = QwenEngine(str(path))
        self.classifier = TextClassifier(self.engine)
        print('STARTUP single_vl_weights_loaded', time.time(), flush=True)

    @modal.method()
    def warmup(self):
        return {'model': 'Qwen3-VL-4B-Instruct', 'ready_at': time.time()}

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
        return generate(self.engine, payload)

    @modal.method()
    def ground(self,jpeg,queries,regions=None,targets=None):
        from assistant.understanding.grounding import ground
        return ground(self.engine,jpeg,queries,regions=regions,targets=targets)

    @modal.method()
    def ground_stream(self,jpeg,queries,regions=None,targets=None):
        from assistant.understanding.grounding import ground_stream
        yield from ground_stream(self.engine,jpeg,queries,regions=regions,targets=targets)

    @modal.method()
    def evaluate(self, job):
        if job.get('texts') is not None:
            return self.classifier.classify(job['texts'])
        if job.get('text') is not None:
            return self.classifier.classify([job['text']])
        return self.engine.image_call(job['jpeg'], job['prompt'], job.get('max_tokens', 96))

def emit(data):
    print('PIPELINE_JSON ' + json.dumps(data, ensure_ascii=False), flush=True)
cpu_image = modal.Image.debian_slim(python_version='3.12').apt_install('libgl1', 'libglib2.0-0').pip_install('rapidocr_onnxruntime==1.4.4', 'onnxruntime==1.20.1', 'numpy<2', 'opencv-python-headless==4.10.0.84')
from assistant.config import ROOT
if modal.is_local():
    cpu_image = cpu_image.add_local_dir(str(ROOT / 'assistant'), '/opt/assistant', copy=True, ignore=['**/__pycache__/**', '**/*.pyc']).add_local_file(str(ROOT / 'config.yaml'), '/opt/config.yaml', copy=True)
cpu_image = cpu_image.env({'PYTHONPATH': '/opt'})

@app.cls(image=cpu_image, cpu=CONFIG['cloud']['cpu_cpu'], memory=CONFIG['cloud']['cpu_memory_mb'], timeout=CONFIG['cloud']['cpu_call_timeout_s'], retries=0, max_containers=1, scaledown_window=CONFIG['cloud']['scaledown_s'])
@modal.concurrent(max_inputs=3)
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
        return self.recognizer.warmup()

    @modal.method()
    def scan_many(self, jpegs, seeds=()):
        return self.recognizer.scan_many(jpegs, seeds)

    @modal.method()
    def track(self,jpeg,seeds=()):
        return self.recognizer.track(jpeg,seeds)

    @modal.method()
    def track_sequence(self,frames,seeds=()):
        return self.recognizer.track_sequence(frames,seeds)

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
        # Two OCR RPCs, one semantic call and one CPU position update can wait
        # independently; slow OCR must not block dispatch of the latter two.
        with ThreadPoolExecutor(max_workers=4) as pool:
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
                    elif op == 'track':
                        result = screen.track.remote(base64.b64decode(req['jpeg']), [dict(s,jpeg=base64.b64decode(s['jpeg'])) for s in req.get('seeds',[])])
                    elif op == 'track_sequence':
                        result = screen.track_sequence.remote([dict(f,jpeg=base64.b64decode(f['jpeg'])) for f in req['frames']], [dict(s,jpeg=base64.b64decode(s['jpeg'])) for s in req.get('seeds',[])])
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
                        result = engine.ground.remote(base64.b64decode(req['jpeg']), req['queries'], req.get('regions'),req.get('targets'))
                    elif op == 'ground_stream':
                        for event in engine.ground_stream.remote_gen(base64.b64decode(req['jpeg']),req['queries'],req.get('regions'),req.get('targets')):
                            emit({'id':req['id'],'progress':event['stage']=='candidate','result':event['result']})
                        return
                    else:
                        raise ValueError('unknown operation')
                    emit({'id': req['id'], 'result': result})
                except Exception as exc:
                    emit({'id': req['id'], 'error': str(exc)})
            for line in sys.stdin:
                pool.submit(execute, json.loads(line))
    signal.alarm(0)
