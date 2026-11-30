from assistant.config import CONFIG
"""Pace an MP4 as a live glasses camera; never precompute inference results."""
import argparse
import subprocess
import time
import urllib.request

def main():
    p = argparse.ArgumentParser()
    p.add_argument('video')
    p.add_argument('--url', default='http://127.0.0.1:18765')
    p.add_argument('--fps', type=float, default=1 / CONFIG['input']['frame_interval_s'])
    p.add_argument('--start', type=float, default=0)
    p.add_argument('--seconds', type=float, default=CONFIG['input']['duration_s'])
    p.add_argument('--width', type=int, default=CONFIG['input']['width'])
    p.add_argument('--slowdown', type=float, default=CONFIG['input']['slowdown'])
    a = p.parse_args()
    if a.slowdown <= 0:
        p.error('slowdown must be positive')
    if not 320 <= a.width <= 1920:
        p.error('width must be between 320 and 1920')
    cmd = ['ffmpeg', '-v', 'error', '-threads', '1', '-ss', str(a.start), '-i', a.video, '-t', str(a.seconds), '-vf', f'fps={a.fps},scale={a.width}:-2', '-threads', '1', '-f', 'image2pipe', '-vcodec', 'mjpeg', '-q:v', '3', 'pipe:1']
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    buffer = b''
    n = 0
    start = None
    launch = time.monotonic()
    try:
        while True:
            block = proc.stdout.read(4096)
            if not block:
                break
            buffer += block
            while b'\xff\xd9' in buffer:
                end = buffer.index(b'\xff\xd9') + 2
                jpeg, buffer = (buffer[:end], buffer[end:])
                if start is None:start=time.monotonic()
                wait = start + n / a.fps * a.slowdown - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                req = urllib.request.Request(a.url + '/frame', data=jpeg, headers={'Content-Type': 'image/jpeg', 'X-Source-Time': str(a.start + n / a.fps)})
                with urllib.request.urlopen(req, timeout=5) as r:
                    r.read()
                n += 1
        proc.wait(timeout=5)
        if proc.returncode:
            raise RuntimeError(f'ffmpeg exit {proc.returncode}')
    finally:
        if proc.poll() is None:
            proc.terminate()
    print(f'Captured {n} frames in {time.monotonic() - (start or launch):.1f}s (startup {((start or launch)-launch):.1f}s)', flush=True)
if __name__ == '__main__':
    main()
