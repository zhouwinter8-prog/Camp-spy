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

from PIL import Image, ImageGrab, ImageChops


ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / 'shots'
DISPLAY = ':98'
BRIDGE = 'http://127.0.0.1:18766'
KEYS = ('status', 'source_ts', 'last_received', 'tasks', 'intents', 'highlights',
        'verification_queue', 'alert', 'latest_frame')


def http(route, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = Request(BRIDGE + route, data=data,
                      headers={'Content-Type': 'application/json'})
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
        time.sleep(.04)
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
        process = subprocess.Popen(command, cwd=ROOT, env=env,
                                   stdout=handle, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        self.processes.append(process)
        return process

    def stop(self, process):
        if process.poll() is not None:
            return
        # Only signal process groups created by this instance; never use pkill.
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
        result = subprocess.run(['xwininfo', '-display', DISPLAY, '-root', '-tree'],
                                capture_output=True, text=True, check=True)
        for line in result.stdout.splitlines():
            if 'Mono' in line:
                self.window = re.search(r'0x[0-9a-f]+', line).group()
                children = subprocess.check_output(
                    ['xwininfo', '-display', DISPLAY, '-id', self.window, '-tree'],
                    text=True)
                child = re.search(r'(0x[0-9a-f]+)[^\n]*640x480', children)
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
        info = subprocess.check_output(
            ['xwininfo', '-display', DISPLAY, '-id', self.window], text=True)
        def field(name):
            return int(re.search(name + r':\s+(-?\d+)', info).group(1))
        x, y = field('Absolute upper-left X'), field('Absolute upper-left Y')
        x += 2
        y += 2
        width, height = 640, 480
        if (width, height) != (640, 480):
            raise RuntimeError('Unexpected Mono dimensions: ' + str((width, height)))
        # Use xwininfo's child viewport, excluding Mono's bottom toolbar/border.
        return ImageGrab.grab(bbox=(x, y, x + width, y + height),
                              xdisplay=DISPLAY).convert('RGB')


def main():
    SHOTS.mkdir(exist_ok=True)
    import shutil,datetime
    previous=[p for p in SHOTS.iterdir() if p.is_file()]
    if previous:
        archive=SHOTS/'old'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S');archive.mkdir(parents=True)
        for p in previous:shutil.move(str(p),archive/p.name)
    c=Capture()
    env=dict(os.environ,DISPLAY=DISPLAY,OMP_NUM_THREADS='1',LP_NUM_THREADS='1')
    for port in (18766,28047):
        with socket.socket() as probe: probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); probe.bind(('127.0.0.1',port))
    if Path('/tmp/.X11-unix/X98').exists(): raise RuntimeError(':98 occupied')
    try:
        c.start(['Xvfb',DISPLAY,'-screen','0','1024x768x24','-nolisten','tcp'],'xvfb.log',env)
        until(lambda:Path('/tmp/.X11-unix/X98').exists(),'Xvfb')
        mock=c.start([sys.executable,'dev/mock_bridge.py'],'mock.log',env)
        until(lambda:http('/dev/status'),'mock')
        c.start([sys.executable,str(ROOT.parents[2]/'tools/sdk.py'),'run','mock-hud.fuiapp','--allow-debug-unsigned','--allow-debug-replace','--profile','diagnostic','--audio-mode','silent','--port','28047','--state-dir','.sim-state'],'simulator.log',env)
        until(c.find_window,'Mono',timeout=60)
        until(lambda:'LIVE_GLASS_READY' in c.log(),'app')
        for i in range(1,15):
            http('/dev/scene',dict(scene=i))
            time.sleep(.6)
            snapshot=http('/dev/status')['state']
            if i==14:c.stop(mock)
            time.sleep(1.4)
            until(lambda:c.image().crop((400,20,620,62)).getchannel('G').getextrema()[1]>0,'visible HUD')
            if i>=3:until(lambda:c.image().crop((160,200,480,300)).getchannel('G').getextrema()[1]>0,'camera below HUD')
            im=c.image();im.save(SHOTS/('%02d.png'%i))
            counts=re.findall(r'HUD_WIDGETS (\d+)',c.log())
            world=im.crop((160,200,480,300))
            c.index[str(i)]=dict(widgets=int(counts[-1]),state=snapshot,bridge_running=i!=14,world_green_max=world.getchannel('G').getextrema()[1],world_red_max=world.getchannel('R').getextrema()[1],world_blue_max=world.getchannel('B').getextrema()[1])
            assert int(counts[-1])<=64
            if i>=3:assert 0<c.index[str(i)]['world_green_max']<=80 and c.index[str(i)]['world_red_max']==c.index[str(i)]['world_blue_max']==0
            if i==5:
                time.sleep(.5);second=c.image();second.save(SHOTS/'05-motion-500ms.png')
                c.index[str(i)]['motion_changed']=bool(ImageChops.difference(im.crop((32,22,608,58)),second.crop((32,22,608,58))).getbbox())
            print('CAPTURED',i,counts[-1],flush=True)
        (SHOTS/'index.json').write_text(json.dumps(c.index,ensure_ascii=False,indent=2))
    finally:c.close()
if __name__=='__main__': main()
