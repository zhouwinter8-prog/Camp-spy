"""Raise the Mono simulator window and capture the actual desktop output."""
import ctypes
import os
from pathlib import Path
import sys
import time
from PIL import ImageGrab
os.environ.setdefault('DISPLAY', ':99')
if not os.environ.get('XAUTHORITY'):
    import subprocess
    for line in subprocess.check_output(['ps', '-eo', 'args'], text=True).splitlines():
        if line.startswith('Xvfb :99 ') and ' -auth ' in line:
            os.environ['XAUTHORITY'] = line.split(' -auth ')[1].split()[0]
            break
x = ctypes.CDLL('libX11.so.6')
x.XOpenDisplay.restype = ctypes.c_void_p
d = x.XOpenDisplay(None)
if not d:
    raise SystemExit('X11 display unavailable')
x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
x.XDefaultRootWindow.restype = ctypes.c_ulong
x.XQueryTree.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)), ctypes.POINTER(ctypes.c_uint)]
x.XFetchName.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_char_p)]
x.XRaiseWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
x.XMoveWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int]
x.XFlush.argtypes = [ctypes.c_void_p]
x.XFree.argtypes = [ctypes.c_void_p]

def walk(w, depth=0):
    root = ctypes.c_ulong()
    parent = ctypes.c_ulong()
    children = ctypes.POINTER(ctypes.c_ulong)()
    n = ctypes.c_uint()
    if not x.XQueryTree(d, w, ctypes.byref(root), ctypes.byref(parent), ctypes.byref(children), ctypes.byref(n)):
        return
    ids = [children[i] for i in range(n.value)]
    if children:
        x.XFree(children)
    for c in ids:
        name = ctypes.c_char_p()
        if x.XFetchName(d, c, ctypes.byref(name)) and name.value:
            s = name.value.decode(errors='replace')
            x.XFree(name)
            if s == 'LLVISION Agent Platform - Mono':
                x.XMoveWindow(d, w, 300, 160)
                x.XRaiseWindow(d, w)
                x.XRaiseWindow(d, c)
        if depth < 2:
            walk(c, depth + 1)
walk(x.XDefaultRootWindow(d))
x.XFlush(d)
time.sleep(0.15)
dest = Path(sys.argv[1])
dest.parent.mkdir(parents=True, exist_ok=True)
ImageGrab.grab(xdisplay=os.environ['DISPLAY']).save(dest)
print(dest)
