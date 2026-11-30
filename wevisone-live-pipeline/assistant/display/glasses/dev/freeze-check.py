"""30-second numbered camera regression in a private Mono display (no cloud).

Run: python3 assistant/display/glasses/dev/freeze-check.py --output runtime/hud-freeze/before
Use --expect-freeze for the unmodified baseline; all processes belong to this run.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[2]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--expect-freeze', action='store_true')
    p.add_argument('--source-project', type=Path, default=ROOT, help='archived project for an identical pre-fix comparison')
    p.add_argument('--display', default=':97')
    p.add_argument('--bridge-port', type=int, default=18778)
    p.add_argument('--sim-port', type=int, default=28059)
    args = p.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    processes, handles = [], []
    env = dict(os.environ, DISPLAY=args.display, OMP_NUM_THREADS='1', LP_NUM_THREADS='1')
    def start(cmd, name):
        h = (out/name).open('w'); handles.append(h)
        proc = subprocess.Popen(cmd, cwd=REPO, env=env, stdout=h, stderr=subprocess.STDOUT, start_new_session=True)
        processes.append(proc)
        return proc
    def http(route, data=None):
        req = Request('http://127.0.0.1:%d'%args.bridge_port+route,
                      data=None if data is None else json.dumps(data).encode(),
                      headers={'Content-Type':'application/json'})
        with urlopen(req, timeout=3) as r: return json.load(r)
    def until(fn, seconds=45):
        end = time.monotonic()+seconds
        while time.monotonic()<end:
            try:
                v=fn()
                if v:return v
            except (OSError, ValueError):pass
            time.sleep(.1)
        raise RuntimeError('startup timed out; see '+str(out))
    def log():return (out/'simulator.log').read_text(errors='replace')
    try:
        for port in (args.bridge_port,args.sim_port):
            with socket.socket() as s:
                s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);s.bind(('127.0.0.1',port))
        if Path('/tmp/.X11-unix/X'+args.display[1:]).exists():raise RuntimeError('display occupied')
        # Build a private copy; production address and source are never rewritten.
        project=out/'project'
        shutil.copytree(args.source_project.resolve(),project,ignore=shutil.ignore_patterns('dist','shots','.sim-state','*.fuiapp','__pycache__'))
        (out/'source-sha256.json').write_text(json.dumps({str(p.relative_to(project)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((project/'src').rglob('*')) if p.is_file()},indent=2))
        config=project/'src/hud/config.js'
        config.write_text(config.read_text().replace(':18765',':'+str(args.bridge_port)))
        with (out/'build.log').open('w') as h:
            subprocess.run([sys.executable,str(REPO/'tools/sdk.py'),'package',str(project),'--output',str(out/'hud.fuiapp'),'--profile','diagnostic','--debug-unsigned'],cwd=REPO,stdout=h,stderr=subprocess.STDOUT,check=True,timeout=90)
        start(['Xvfb',args.display,'-screen','0','1024x768x24','-nolisten','tcp'],'xvfb.log')
        until(lambda:Path('/tmp/.X11-unix/X'+args.display[1:]).exists())
        start([sys.executable,str(ROOT/'dev/mock_bridge.py'),'--port',str(args.bridge_port)],'mock.log')
        until(lambda:http('/dev/status'))
        start([sys.executable,str(REPO/'tools/sdk.py'),'run',str(out/'hud.fuiapp'),'--profile','diagnostic','--state-dir',str(out/'sim-state'),'--port',str(args.sim_port),'--display-mode','mono','--allow-debug-unsigned','--allow-debug-replace','--audio-mode','silent'],'simulator.log')
        until(lambda:'LIVE_GLASS_READY' in log(),60)
        import capture
        capture.DISPLAY=args.display
        capture.SHOTS=out
        native=capture.Capture()
        until(native.find_window)
        recording=start(['ffmpeg','-v','error','-f','x11grab','-framerate','4','-video_size','1024x768','-i',args.display+'+0,0','-an','-c:v','libx264','-preset','ultrafast','-crf','26','-threads','1','-pix_fmt','yuv420p','-y',str(out/'hud.mp4')],'recording.log')
        http('/dev/stream',{})
        # Do not count the host startup/first scene transition as a freeze.
        # Wait for a real numbered frame, using pixels rather than receipts.
        def numbered():
            im=native.image()
            values=[im.getpixel((60+bit*80,260))[1] for bit in range(7)]
            return any(v>30 for v in values) and all(4<=v<=9 or 38<=v<=65 for v in values)
        until(numbered,15)
        samples=[];began=time.monotonic()
        for second in range(1,31):
            time.sleep(max(0,began+second-time.monotonic()))
            im=native.image()
            im.save(out/('%02d.png'%second))
            values=[im.getpixel((60+bit*80,260))[1] for bit in range(7)]
            frame=sum((1<<bit) for bit,v in enumerate(values) if v>30)
            region=im.crop((40,220,600,300))
            samples.append(dict(second=second,frame_id=frame,green=values,sha256=hashlib.sha256(region.tobytes()).hexdigest()))
        recording.send_signal(signal.SIGINT);recording.wait(timeout=10)
        status=http('/dev/status');(out/'bridge-status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2))
        text=log();counts=[int(n) for n in re.findall(r'HUD_WIDGETS (\d+)',text)]
        changes=sum(a['sha256']!=b['sha256'] for a,b in zip(samples,samples[1:]))
        stats=dict(seconds=30,changed_intervals=changes,total_intervals=29,unique_pixel_frames=len({s['sha256'] for s in samples}),composition_failures=text.count('Composition preparation did not continue'),deleted_widgets=text.count('removing from  _widgets'),max_widgets=max(counts,default=0),receipts=sum(e['route']=='/camera-displayed' for e in status['events']),samples=samples)
        (out/'stats.json').write_text(json.dumps(stats,indent=2))
        print(json.dumps({k:v for k,v in stats.items() if k!='samples'}),flush=True)
        if args.expect_freeze:
            assert changes<29 or stats['composition_failures']>0, 'baseline did not reproduce a freeze'
        else:
            assert changes==29, 'camera pixels froze'
            assert all(s['frame_id']>0 for s in samples), 'numbered camera never appeared'
            assert all(b['frame_id']>a['frame_id'] for a,b in zip(samples,samples[1:])), 'displayed IDs must advance'
            assert stats['composition_failures']==0
            assert stats['deleted_widgets']==0
            assert 'CAMERA_ERROR' not in text
            assert 0<stats['max_widgets']<=64
    finally:
        for proc in reversed(processes):
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGTERM)
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
        for h in handles:h.close()
        (out/'processes-stopped.json').write_text(json.dumps([dict(pid=p.pid,exit=p.poll()) for p in processes],indent=2))

if __name__=='__main__':main()
