"""Current replay entry point; accepts --cases, --recorded and --out."""
import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
if __name__ == '__main__':
    runpy.run_module('eval.agent.replay_agent2', run_name='__main__')
