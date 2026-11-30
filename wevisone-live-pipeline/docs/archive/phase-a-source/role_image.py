"""Cached co-resident BF16 weights; this defines no additional GPU service."""
from pathlib import Path
import modal
image=None
if modal.is_local():
 import sys
 ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT.parent))
 from modal_app import image as base_image
 from text_classifier import TEXT_MODEL,TEXT_REV
 # Immutable weights precede frequently edited application files.
 weights=base_image.run_commands("HF_HUB_DISABLE_XET=1 timeout 180 python -c \"from huggingface_hub import snapshot_download; snapshot_download('"+TEXT_MODEL+"',revision='"+TEXT_REV+"',local_dir='/opt/text-model',allow_patterns=['*.json','*.safetensors','*.txt','*.model','LICENSE'])\"")
 image=weights.add_local_file(str(ROOT/'text_classifier.py'),'/opt/text_classifier.py',copy=True).add_local_file(str(ROOT/'taxonomy.json'),'/opt/taxonomy.json',copy=True).add_local_file(str(ROOT/'understanding.py'),'/opt/understanding.py',copy=True).add_local_file(str(ROOT/'realtime_policy.py'),'/opt/realtime_policy.py',copy=True).add_local_file(str(ROOT/'tracking.py'),'/opt/tracking.py',copy=True).add_local_file(str(ROOT/'board_icon.py'),'/opt/board_icon.py',copy=True).add_local_file(str(ROOT/'icon_split.py'),'/opt/icon_split.py',copy=True)
