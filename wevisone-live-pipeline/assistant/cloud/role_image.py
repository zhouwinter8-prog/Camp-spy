"""Single VL runtime. Cached weights live in Volume, never in the local filesystem."""
import modal
from assistant.config import ROOT
image = None
if modal.is_local():
    image = (modal.Image.debian_slim(python_version='3.12')
             .pip_install('torch==2.6.0', 'torchvision==0.21.0', 'transformers==4.57.3',
                          'accelerate', 'Pillow', 'numpy<2')
             .add_local_dir(str(ROOT / 'assistant'), '/opt/assistant', copy=True, ignore=['**/__pycache__/**', '**/*.pyc'])
             .add_local_file(str(ROOT / 'config.yaml'), '/opt/config.yaml', copy=True)
             .env({'PYTHONPATH': '/opt', 'HF_HUB_DISABLE_XET': '1'}))
