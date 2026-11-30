"""Observation-only wrapper: export backend call timings without scheduling changes."""
import json
import runpy
import sys
import os
import time
from pathlib import Path
root = Path(sys.argv.pop(1))
sys.path.insert(0, str(root))
if os.environ.get('UNIFY_TRACE'):
    from eval.replay import install
    install(os.environ['UNIFY_TRACE'])
from assistant.pipeline import Pipeline
original = Pipeline.export

def export(self):
    original(self)
    (self.folder / 'gpu-service.json').write_text(json.dumps(self.calls, ensure_ascii=False, indent=2))
Pipeline.export = export
if os.environ.get('SLOW15_TEXT_EVAL'):
    original_work = Pipeline.work

    def work(self):
        factory = self.backend_factory

        def evaluated(folder):
            backend = factory(folder)
            dev = json.loads((root / 'eval/text_classification.draft.json').read_text())['items']
            held = [dict(text=t, expected=c) for t, c in [('LEGO', '玩具店'), ('BEAUTY&SALON', '美发店'), ('Tabi', '未知'), ('Roca', '未知'), ('女洗手间', '厕所标识'), ('小心地滑', '警示标识'), ('便后请冲水', '提示标识')]]
            cases = dev + held
            result = backend.rpc('classify_eval', texts=[x['text'] for x in cases])
            (self.folder / 'text-evaluation.json').write_text(json.dumps(dict(dev_count=len(dev), cases=cases, result=result), ensure_ascii=False, indent=2))
            return backend
        self.backend_factory = evaluated
        return original_work(self)
    Pipeline.work = work
runpy.run_path(str(root / 'server.py'), run_name='__main__')
