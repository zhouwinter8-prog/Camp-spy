"""Start the bridge with the same checked Python environment as cloud clients."""
import importlib.util
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
def main():
    required=('PIL','modal')
    missing=[name for name in required if importlib.util.find_spec(name) is None]
    if missing:
        python=Path.home()/'.local/share/uv/tools/modal/bin/python'
        if python.exists() and python.resolve()!=Path(sys.executable).resolve():
            os.execv(str(python),[str(python),'-B',str(Path(__file__).resolve()),*sys.argv[1:]])
        raise SystemExit('Missing '+', '.join(missing)+'. Install: uv tool install --with pillow modal')
    sys.path.insert(0,str(ROOT));os.chdir(ROOT)
    from assistant.input.server import main as serve
    serve()
if __name__=='__main__':main()
