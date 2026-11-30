"""Independent sequential one-A10G measurement app; product app is never touched."""
import os
from pathlib import Path
import modal
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
phase=os.environ.get('COMPARE_PHASE','base')
image=None
if modal.is_local():
    import sys
    sys.path.insert(0,str(ROOT.parent))
    from assistant.cloud.role_image import image as baseline
    image=baseline if phase=='base' else baseline.pip_install('transformers==4.57.3')
    image=image.add_local_dir(str(HERE),'/opt/eval/model_compare',copy=True,ignore=['raw/**','**/*.log','**/*.reference.txt','REPORT.md','report.py','scored.json','*-D-semantic.json','billing-all.json','*-driver.log','run_phase.py','check_billing.py']).add_local_file(str(ROOT/'eval/__init__.py'),'/opt/eval/__init__.py',copy=True).env({'PYTHONPATH':'/opt','COMPARE_PHASE':phase,'HF_HUB_DISABLE_XET':'1'})
app=modal.App('irisview-model-compare',include_source=False)
weights=modal.Volume.from_name('irisview-model-compare-20261107',create_if_missing=True)
@app.cls(image=image,gpu='A10G',cpu=2,memory=16384,timeout=1200,startup_timeout=180,min_containers=0,max_containers=1,scaledown_window=10,retries=0,volumes={'/weights':weights})
class Runner:
    @modal.enter()
    def setup(self):
        from eval.model_compare.runtime import Engines
        self.runtime=Engines()
    @modal.method()
    def load(self,kind,revision):
        result=self.runtime.load(kind,revision);weights.commit();return result
    @modal.method()
    def infer(self,job):return self.runtime.infer(job)
    @modal.method()
    def close(self):
        self.runtime.unload();return self.runtime.memory()
