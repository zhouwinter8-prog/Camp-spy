"""JSON-compatible YAML; one immutable configuration per process."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / 'config.yaml').read_text())

def setting(section, key):
    return CONFIG[section][key]
