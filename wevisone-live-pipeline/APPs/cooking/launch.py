"""Start the local bridge and a separate native IrisView application in WSL."""
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import urllib.request

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parent
REPO = MODULE_ROOT.parent
RUNTIME = HERE / ".runtime"
LOCAL = Path.home() / ".local/share/irisview-hac"
SDK_PYTHON = Path(os.environ.get("COOKING_SDK_PYTHON", str(LOCAL / "venv/bin/python"))).expanduser()
APP_PYTHON = Path(os.environ.get("COOKING_APP_PYTHON", str(LOCAL / "cooking-venv/bin/python"))).expanduser()


def sdk_path(repo):
    override = os.environ.get("COOKING_SDK_PATH")
    if override:
        return Path(override).expanduser().resolve()
    local_wrapper = repo.parent / "sdk-local.py"
    return local_wrapper if local_wrapper.is_file() else repo / "tools/sdk.py"


SDK = sdk_path(REPO)


def listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def health():
    try:
        with urllib.request.urlopen("http://127.0.0.1:18776/health", timeout=1) as response:
            return json.load(response)
    except (OSError, ValueError):
        return {}


def background(command, name):
    with (RUNTIME / (name + ".log")).open("ab") as output:
        process = subprocess.Popen(command, cwd=MODULE_ROOT, stdout=output, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, start_new_session=True, env=os.environ.copy())
    (RUNTIME / (name + ".pid")).write_text(str(process.pid), encoding="ascii")
    return process


def owns_simulator():
    try:
        pid = int((RUNTIME / "simulator.pid").read_text())
        args = Path(f"/proc/{pid}/cmdline").read_bytes().decode().split("\0")
        port_index = args.index("--port")
        return str(SDK) in args and str(RUNTIME / "cooking-copilot.fuiapp") in args and args[port_index + 1] == "28076"
    except (OSError, ValueError, IndexError):
        return False


def configure_model_runtime():
    # WSL launches a Windows-authenticated Zion CLI only when its local runtime exists.
    # Keep explicit environment overrides, including an intentionally empty value.
    paths = (
        ("ZION_WINDOWS_NODE", Path("/mnt/e/Environment/node/node.exe"), "/mnt/e/Environment/node/node.exe"),
        ("ZION_WINDOWS_NPX", Path("/mnt/e/Environment/node/node_modules/npm/bin/npx-cli.js"),
         "E:/Environment/node/node_modules/npm/bin/npx-cli.js"),
    )
    for key, local_path, value in paths:
        if local_path.is_file():
            os.environ.setdefault(key, value)


def main():
    configure_model_runtime()
    RUNTIME.mkdir(exist_ok=True)
    if not SDK_PYTHON.is_file() or not APP_PYTHON.is_file():
        raise SystemExit("Missing local runtime; see APPs/cooking/README.md and SPEECH-SETUP.md")
    if not SDK.is_file():
        raise SystemExit("Missing IrisView SDK wrapper; set COOKING_SDK_PATH or see APPs/cooking/README.md")
    if listening(18776) and health().get("service") != "cooking-copilot":
        raise SystemExit("Port 18776 belongs to another application; nothing was stopped.")
    if not listening(18776):
        process = background([str(APP_PYTHON), "-m", "cooking.server", "--runtime-dir", str(RUNTIME)], "service")
        for _ in range(40):
            if health().get("service") == "cooking-copilot":
                break
            if process.poll() is not None:
                raise SystemExit("Bridge exited; see APPs/cooking/.runtime/service.log")
            time.sleep(0.25)
        else:
            raise SystemExit("Bridge startup timed out; see APPs/cooking/.runtime/service.log")
    already_running = listening(28076)
    if already_running and not owns_simulator():
        raise SystemExit("Port 28076 is not owned by this launcher's current simulator process; nothing was stopped.")
    launched_at = time.time()
    if not already_running:
        subprocess.run([str(SDK_PYTHON), str(SDK), "build", str(HERE / "glasses")], check=True)
        package = RUNTIME / "cooking-copilot.fuiapp"
        subprocess.run([str(SDK_PYTHON), str(SDK), "package", str(HERE / "glasses"),
                        "--output", str(package), "--debug-unsigned"], check=True)
        process = background([str(SDK_PYTHON), str(SDK), "run", str(package),
            "--allow-debug-unsigned", "--allow-debug-replace", "--display-mode", "mono",
            "--audio-mode", "desktop", "--port", "28076", "--state-dir",
            str(Path.home() / ".local/state/irisview-hac/cooking-copilot")], "simulator")
    for _ in range(60):
        if not owns_simulator():
            raise SystemExit("Simulator exited; see APPs/cooking/.runtime/simulator.log")
        if (health().get("native_ready_at") or 0) >= launched_at:
            break
        time.sleep(0.25)
    else:
        raise SystemExit("No fresh native Presented heartbeat; see APPs/cooking/.runtime/simulator.log")
    print(json.dumps({"controller": "http://127.0.0.1:18776/", "simulator_port": 28076,
                      "speech": health().get("asr"), "logs": str(RUNTIME)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
