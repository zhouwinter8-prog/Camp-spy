"""Cached co-resident BF16 weights; this defines no additional GPU service."""
import modal
image = None
if modal.is_local():
    import sys
    from assistant.config import ROOT
    sys.path.insert(0, str(ROOT.parent))
    from modal_app import image as base_image
    from assistant.understanding.text_classifier import TEXT_MODEL, TEXT_REV
    if TEXT_MODEL != "Qwen/Qwen3-4B-Instruct-2507":
        raise ValueError("alternate model requires an explicitly validated cached image; no implicit download")
    weights = base_image.run_commands('HF_HUB_DISABLE_XET=1 timeout 180 python -c "from huggingface_hub import snapshot_download; snapshot_download(\'' + TEXT_MODEL + "',revision='" + TEXT_REV + '\',local_dir=\'/opt/text-model\',allow_patterns=[\'*.json\',\'*.safetensors\',\'*.txt\',\'*.model\',\'LICENSE\'])"')
    image = weights.add_local_dir(str(ROOT / 'assistant'), '/opt/assistant', copy=True).add_local_file(str(ROOT / 'config.yaml'), '/opt/config.yaml', copy=True).env({'PYTHONPATH': '/opt'})
