"""Capture isolated Mono HUD stages, with mock, camera and pixel evidence."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from PIL import ImageGrab
ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / 'shots'
DISPLAY = ':98'
BRIDGE = 'http://127.0.0.1:18766'
KEYS = ('status', 'source_ts', 'last_received', 'tasks', 'highlights', 'verification_queue', 'alert', 'latest_frame')

def http(route, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = Request(BRIDGE + route, data=data, headers={'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=45) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(route + ': ' + error.read().decode()) from error

def until(check, description, timeout=40):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        try:
            value = check()
            if value:
                return value
        except (OSError, ValueError) as error:
            last = error
        time.sleep(0.04)
    raise RuntimeError('Timed out: ' + description + '; last=' + str(last))

class Capture:

    def __init__(self):
        self.processes = []
        self.handles = []
        self.index = {}
        self.window = None
        self.xlib = ctypes.CDLL('libX11.so.6')
        self.xlib.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.xlib.XOpenDisplay.restype = ctypes.c_void_p
        self.xlib.XRaiseWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        self.xlib.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.xlib.XCloseDisplay.argtypes = [ctypes.c_void_p]

    def start(self, command, log, env=None):
        handle = open(SHOTS / log, 'w')
        self.handles.append(handle)
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT, start_new_session=True)
        self.processes.append(process)
        return process

    def stop(self, process):
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)

    def close(self):
        for process in reversed(self.processes):
            self.stop(process)
        for handle in self.handles:
            handle.close()

    def log(self):
        return (SHOTS / 'simulator.log').read_text(errors='replace')

    def find_window(self):
        result = subprocess.run(['xwininfo', '-display', DISPLAY, '-root', '-tree'], capture_output=True, text=True, check=True)
        for line in result.stdout.splitlines():
            if 'Mono' in line:
                self.window = re.search('0x[0-9a-f]+', line).group()
                children = subprocess.check_output(['xwininfo', '-display', DISPLAY, '-id', self.window, '-tree'], text=True)
                child = re.search('(0x[0-9a-f]+)[^\\n]*640x480', children)
                if child:
                    self.viewport = child.group(1)
                    return self.window
        return None

    def image(self):
        display = self.xlib.XOpenDisplay(DISPLAY.encode())
        if not display:
            raise RuntimeError('Cannot open isolated X display')
        try:
            self.xlib.XRaiseWindow(display, int(self.window, 16))
            self.xlib.XSync(display, 0)
        finally:
            self.xlib.XCloseDisplay(display)
        info = subprocess.check_output(['xwininfo', '-display', DISPLAY, '-id', self.viewport], text=True)

        def field(name):
            return int(re.search(name + ':\\s+(-?\\d+)', info).group(1))
        x, y = (field('Absolute upper-left X'), field('Absolute upper-left Y'))
        width, height = (field('Width'), field('Height'))
        if (width, height) != (640, 480):
            raise RuntimeError('Unexpected Mono dimensions: ' + str((width, height)))
        return ImageGrab.grab(bbox=(x, y, x + width, y + height), xdisplay=DISPLAY).convert('RGB')

    def stage(self, phase, t, **flags):
        offset = len(self.log())
        control = http('/dev/control', dict(phase=phase, t=t, **flags))
        frame_id = control['frame_id']
        expected_ts = 11 + t

        def ready():
            status = http('/dev/status')
            if status['phase'] != phase or not status['state_served']:
                return False
            if flags.get('waiting'):
                return 'LIVE_GLASS_READY' in self.log() and status
            matched = any((ack['frame_id'] == frame_id and abs(ack['source_ts'] - expected_ts) < 0.001 for ack in status['camera_acks']))
            mode = 'review' if flags.get('review') else 'live'
            logged = re.search('HUD_CAMERA\\s+([0-9.]+)\\s+' + mode, self.log()[offset:])
            return status if matched and logged and (abs(float(logged.group(1)) - expected_ts) < 0.001) else False
        status = until(ready, phase + ' camera decoded and acknowledged')
        return (status, offset)

    def save(self, phase, status, predicate=None, extra=None):

        def visible():
            image = self.image()
            return image if predicate is None or predicate(image) else None
        try:
            image = until(visible, phase + ' rendered pixels', timeout=20)
        except RuntimeError:
            self.image().save(SHOTS / 'capture-failure.png')
            raise
        filename = phase + '.png'
        image.save(SHOTS / filename)
        state = status['state']
        frames = re.findall('application frame (\\d+):[^\\n]*leftLit=(\\d+)', (ROOT / '.sim-state/logs/simulator-release-off.log').read_text(errors='replace'))
        self.index[filename] = dict(phase=phase, source_ts=state['source_ts'], state={key: state.get(key) for key in KEYS}, captured_at=time.time(), window_id=self.window, simulator_frame=int(frames[-1][0]) if frames else None, camera_ack=next((ack for ack in reversed(status['camera_acks']) if ack['frame_id'] == state['latest_frame']), None), **extra or {})
        if phase == '05-locked':
            self.index[filename]['corner_green'] = green_max(image, (131, 102, 171, 106))
        (SHOTS / 'index.json').write_text(json.dumps(self.index, ensure_ascii=False, indent=2) + '\n')
        print('CAPTURED ' + phase, flush=True)
        return image

def green_max(image, bounds):
    return image.crop(bounds).getchannel('G').getextrema()[1]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume', action='store_true', help='Preserve 01–08 and capture 09–10 only')
    args = parser.parse_args()
    if "BRIDGE: 'http://127.0.0.1:18766'" not in (ROOT / 'src/hud/config.js').read_text():
        raise RuntimeError('Build mock-hud.fuiapp with BRIDGE=18766 first')
    experiments = subprocess.run(['pgrep', '-af', 'instrument_server.py|feed_video.py|run_slow15'], capture_output=True, text=True)
    if experiments.returncode != 1:
        raise RuntimeError('Experiment check is not empty: ' + experiments.stdout)
    xlock = Path('/tmp/.X98-lock')
    xsocket = Path('/tmp/.X11-unix/X98')
    if xlock.exists() or xsocket.exists():
        pid = int(xlock.read_text().strip()) if xlock.exists() else None
        probe = subprocess.run(['xwininfo', '-display', DISPLAY, '-root'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if probe.returncode == 0 or pid is None or Path('/proc/' + str(pid)).exists():
            raise RuntimeError(':98 is already occupied')
        xlock.unlink(missing_ok=True)
        xsocket.unlink(missing_ok=True)
    for port in (18766, 28047):
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(('127.0.0.1', port))
    SHOTS.mkdir(exist_ok=True)
    if not args.resume:
        for old in SHOTS.glob('*.png'):
            old.unlink()
    capture = Capture()
    if args.resume:
        capture.index = json.loads((SHOTS / 'index.json').read_text())
        if len(capture.index) < 8:
            raise RuntimeError('Resume requires 01–08 evidence')
        for name in ('simulator.log', 'mock.log'):
            (SHOTS / name).rename(SHOTS / ('previous-' + name))
    env = dict(os.environ, DISPLAY=DISPLAY, PYTHONUNBUFFERED='1', OMP_NUM_THREADS='1', LP_NUM_THREADS='1')
    try:
        capture.start(['Xvfb', DISPLAY, '-screen', '0', '1024x768x24', '-nolisten', 'tcp'], 'xvfb.log', env)
        until(lambda: Path('/tmp/.X11-unix/X98').exists(), 'Xvfb')
        mock = capture.start([sys.executable, 'dev/mock_bridge.py'], 'mock.log', env)
        until(lambda: http('/dev/status'), 'mock server')
        for t in (0, 1, 1.8, 2.5, 4.1, 14.2, 16.4, 18.3):
            http('/dev/control', dict(phase='preparing', t=t))
        http('/dev/control', dict(phase='ready', t=0, waiting=True))
        capture.start([sys.executable, '../sdk.py', 'run', 'mock-hud.fuiapp', '--allow-debug-unsigned', '--allow-debug-replace', '--audio-mode', 'silent', '--port', '28047', '--state-dir', '.sim-state'], 'simulator.log', env)
        until(capture.find_window, 'Mono window', timeout=60)
        if not args.resume:
            status, _ = capture.stage('01-waiting', 0, waiting=True)
            capture.save('01-waiting', status, lambda im: green_max(im, (150, 200, 500, 280)) == 114 and green_max(im, (0, 0, 640, 480)) == 114, {'synchronization': 'waiting has no camera PNG; ready log, state poll and visible prompt'})
            status, _ = capture.stage('02-observe', 0)
            capture.save('02-observe', status, lambda im: green_max(im, (32, 72, 176, 288)) == 114)
            status, _ = capture.stage('03-candidate', 1)
            capture.save('03-candidate', status, lambda im: im.getpixel((179, 115))[1] == 114)
            status, _ = capture.stage('04-thinking', 1.8)
            capture.save('04-thinking', status, lambda im: im.getpixel((179, 105))[1] == 114)
            status, _ = capture.stage('05-locked', 2.5)
            capture.save('05-locked', status, lambda im: green_max(im, (131, 102, 171, 106)) >= 152, {'synchronization': 'camera ack plus newly confirmed corner; corner_green records actual flash/high ink'})
            status, _ = capture.stage('06-expired', 4.1)
            capture.save('06-expired', status, lambda im: im.getpixel((140, 103))[1] == 80, {'synchronization': 'camera ack plus previous corner at lum-low before fade'})
            until(lambda: green_max(capture.image(), (32, 330, 608, 450)) < 100, 'confirmation card exited', timeout=12)
            status, _ = capture.stage('07-two-candidates', 14.2)
            capture.save('07-two-candidates', status, lambda im: green_max(im, (334, 140, 368, 144)) == 114)
            status, offset = capture.stage('08-alert', 16.4)
            until(lambda: 'HUD_DISPLAYED' in capture.log()[offset:] and http('/dev/status')['display_acks'], 'displayed acknowledgement')
            time.sleep(1.35)
            status = http('/dev/status')
            capture.save('08-alert', status, lambda im: green_max(im, (32, 24, 60, 52)) == 152 and green_max(im, (32, 358, 608, 400)) == 152, {'display_acks': status['display_acks'], 'alert_pulse_completed': True})
        else:
            capture.stage('resume-alert', 16.4)
            time.sleep(1.35)
        last_state = http('/dev/status')
        capture.stop(mock)
        until(lambda: green_max(capture.image(), (32, 72, 176, 288)) == 80, 'disconnected task rail dimmed')
        time.sleep(1.1)
        capture.save('09-disconnected', last_state, lambda im: 0 < green_max(im, (32, 24, 60, 52)) <= 80 and green_max(im, (64, 24, 280, 56)) == 80, {'bridge_running': False, 'state_note': 'last /state before stopping mock; no /state exists at capture', 'observed_status': '连接中断', 'mock_exit_code': mock.returncode})
        capture.start([sys.executable, 'dev/mock_bridge.py'], 'mock-review.log', env)
        until(lambda: http('/dev/status'), 'restarted review mock')
        status, _ = capture.stage('10-review', 18.3, review=True)
        time.sleep(0.7)
        status = http('/dev/status')
        capture.save('10-review', status, lambda im: green_max(im, (392, 24, 608, 56)) == 152, {'mode': 'review'})
        if len(capture.index) != 10:
            raise RuntimeError('Expected exactly ten captures')
    finally:
        capture.close()
if __name__ == '__main__':
    main()
