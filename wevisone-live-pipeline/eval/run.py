"""Sole bounded live driver. The B refactor never invokes this for a second run."""
import argparse,hashlib,json,os,signal,subprocess,sys,threading,time,urllib.request
from pathlib import Path
from assistant.config import ROOT,CONFIG
from assistant.cloud.budget import budget,billing

def request(route,data=None):
    raw=None if data is None else json.dumps(data).encode()
    url=f"http://127.0.0.1:{CONFIG['input']['port']}"+route
    with urllib.request.urlopen(urllib.request.Request(url,data=raw,headers={'Content-Type':'application/json'}),timeout=45) as r:
        return json.load(r)

def display_env():
    env=dict(os.environ,DISPLAY=CONFIG['recording']['display'])
    if not env.get('XAUTHORITY'):
        for line in subprocess.check_output(['ps','-eo','args'],text=True).splitlines():
            if line.startswith('Xvfb '+env['DISPLAY']+' ') and ' -auth ' in line:
                env['XAUTHORITY']=line.split(' -auth ')[1].split()[0]
                break
    return env

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--video',required=True,type=Path)
    p.add_argument('--tasks',required=True)
    p.add_argument('--slowdown',type=float,default=CONFIG['input']['slowdown'])
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--preflight',type=Path)
    p.add_argument('--diagnostic',action='store_true',help='Run at the requested pace even when capacity is insufficient; retain watchdogs')
    p.add_argument('--voice-pcm',type=Path)
    p.add_argument('--seconds',type=float,default=CONFIG['input']['duration_s'])
    p.add_argument('--dry-run',action='store_true')
    p.add_argument('--headless',action='store_true',help='Infer video without simulator, screenshots or screen recording')
    a=p.parse_args()
    if a.slowdown<=0:p.error('slowdown must be positive')
    gate=json.loads(a.preflight.read_text()) if a.preflight else dict(passes=False,estimated_gpu_seconds=None)
    if not a.diagnostic and (not gate['passes'] or gate['estimated_gpu_seconds']>=CONFIG['budget']['gpu_limit_s']):
        raise RuntimeError('Capacity gate failed; use --diagnostic for a bounded diagnostic run')
    if not a.video.is_file():raise FileNotFoundError(a.video)
    folder=a.out.resolve()
    if (folder/'started.json').exists():raise RuntimeError('Already started; use a new explicitly authorized run directory')
    if a.dry_run:
        print(json.dumps(dict(video=str(a.video),tasks=a.tasks,slowdown=a.slowdown,out=str(folder),estimated_gpu_seconds=gate['estimated_gpu_seconds'],starts_cloud=False),ensure_ascii=False))
        return
    execute(a,folder,gate)

def execute(a,folder,gate):
    import asyncio
    limits=CONFIG['budget'];modal=str(Path.home()/'.local/share/uv/tools/modal/bin/modal')
    budget(folder,'single paced native inference',[100,limits['driver_stop_s']],
           ['one input pass','first inference error','driver watchdog; bridge/worker deadlines','stop app and retrieve billing'],
           cost=[.04,.16],estimated_gpu_s=gate['estimated_gpu_seconds'],gpu='one A10G, existing models',slowdown=a.slowdown)
    (folder/'started.json').write_text(json.dumps(dict(at=time.time(),video=str(a.video),tasks=a.tasks)))
    files=list((ROOT/'assistant').rglob('*.py'))+[ROOT/'config.yaml']+list((ROOT/'assistant/understanding').glob('*.json'))
    (folder/'source-freeze.json').write_text(json.dumps({str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},indent=2))
    proc=None;rec=None;finished=threading.Event();log=(folder/'bridge-console.log').open('w')
    def stop_app():
        file=folder/'modal-app.json'
        if file.exists():
            app=json.loads(file.read_text())['app_id']
            r=subprocess.run([modal,'app','stop','--yes',app],capture_output=True,text=True,timeout=18)
            (folder/'stop-app.log').write_text(r.stdout+r.stderr)
            return app
    def watchdog():
        if not finished.wait(limits['driver_stop_s']):
            try:stop_app()
            except Exception as e:(folder/'watchdog-error.txt').write_text(str(e))
    threading.Thread(target=watchdog,daemon=True).start()
    try:
        env=dict(os.environ,PIPELINE_SLOWDOWN=str(a.slowdown),REPLAY_TRACE=str(folder))
        proc=subprocess.Popen([sys.executable,'-B',str(ROOT/'tools/bridge.py'),'--seconds',str(limits['bridge_stop_s']),'--run-dir',str(folder),'--source',str(a.video.resolve())],cwd=ROOT,env=env,stdout=log,stderr=log)
        deadline=time.monotonic()+limits['startup_timeout_s']
        while True:
            if proc.poll() is not None:raise RuntimeError('bridge exited')
            try:
                state=request('/state')
                if state['status']=='error':raise RuntimeError(state)
                if state.get('backend_ready'):break
            except (OSError,urllib.error.URLError):pass
            if time.monotonic()>deadline:raise TimeoutError('warmup')
            time.sleep(.4)
        if a.voice_pcm:
            request('/voice/start',{'start':True})
            time.sleep(3)
            raw=a.voice_pcm.read_bytes()
            req=urllib.request.Request('http://127.0.0.1:18765/voice',data=raw,headers={'Content-Type':'application/octet-stream'})
            with urllib.request.urlopen(req,timeout=60) as response:voice=json.load(response)
            (folder/'voice-result.json').write_text(json.dumps(voice,ensure_ascii=False,indent=2))
        task_reply=request('/command',{'text':a.tasks})
        (folder/'task-result.json').write_text(json.dumps(task_reply,ensure_ascii=False,indent=2))
        time.sleep(1)
        if not a.headless:
            subprocess.run([sys.executable,'-m','tools.capture_native',str(folder/'native-before.png')],cwd=ROOT,check=True)
            recording=CONFIG['recording'];capture=(folder/'capture.log').open('w')
            rec=subprocess.Popen(['ffmpeg','-v','warning','-f','x11grab','-framerate',str(recording['fps']),'-video_size',recording['size'],'-i',recording['display']+'+'+recording['offset'],'-an','-c:v','libx264','-preset','ultrafast','-crf',str(recording['crf']),'-threads','1','-pix_fmt','yuv420p','-movflags','+faststart','-y',str(folder/'simulator-inference.mp4')],env=display_env(),stderr=capture)
        feed=subprocess.run([sys.executable,'-m','assistant.input.feed_video',str(a.video.resolve()),'--seconds',str(a.seconds),'--width',str(CONFIG['input']['width']),'--fps',str(1/CONFIG['input']['frame_interval_s']),'--slowdown',str(a.slowdown)],cwd=ROOT,capture_output=True,text=True,timeout=a.seconds*a.slowdown+15)
        (folder/'feed.log').write_text(feed.stdout+feed.stderr);feed.check_returncode()
        request('/eof',{'end':True});deadline=time.monotonic()+limits['drain_timeout_s']
        while True:
            state=request('/state')
            if state['status'] in ['stopped','error']:break
            if time.monotonic()>deadline:raise TimeoutError('drain')
            time.sleep(.5)
        time.sleep(3)
        (folder/'final-state.json').write_text(json.dumps(request('/state'),ensure_ascii=False,indent=2))
        if not a.headless:
            subprocess.run([sys.executable,'-m','tools.capture_native',str(folder/'native-after.png')],cwd=ROOT,check=True)
        if state['status']=='error':raise RuntimeError(state)
    finally:
        if rec and rec.poll() is None:rec.send_signal(signal.SIGINT);rec.wait(timeout=10)
        if proc and proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=20)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
        try:
            app=stop_app()
            if app:
                try:
                    py=str(Path.home()/'.local/share/uv/tools/modal/bin/python')
                    code='import asyncio;from assistant.cloud.budget import billing;asyncio.run(asyncio.wait_for(billing('+repr(str(folder))+','+repr(app)+'),20))'
                    subprocess.run([py,'-B','-c',code],cwd=ROOT,check=True,timeout=25,capture_output=True)
                except Exception as e:(folder/'billing-error.txt').write_text(str(e))
            r=subprocess.run([modal,'app','list','--json'],capture_output=True,text=True,timeout=20)
            (folder/'app-status.json').write_text(r.stdout)
        finally:
            finished.set();log.close()
            (folder/'driver-finished.json').write_text(json.dumps(dict(at=time.time())))
if __name__=='__main__':main()
