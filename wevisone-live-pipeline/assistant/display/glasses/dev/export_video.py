"""Burn the production HUD into a source MP4; offline replay, no SDK or inference.

Inputs: a recorded pipeline run, an explicit HUD timeline, or labelled UI fixtures.
Streams frames through Pillow and single-thread ffmpeg; preserves source audio.
"""
import argparse
from bisect import bisect_right
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import time

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
FONT = '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'


def load(path):
    return json.loads(Path(path).read_text())


def probe(path):
    return json.loads(subprocess.check_output([
        'ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)]))


def geometry(width, height):
    """Integer contain rectangle shared by ffmpeg, pixels and all box projections."""
    scale = min(640/width, 360/height)
    w, h = max(1,round(width*scale)), max(1,round(height*scale))
    return (640-w)//2, 60+(360-h)//2, w, h


def project(box, size, viewport):
    x,y,w,h=viewport
    a,b,c,d=box
    width,height=size
    a,c=max(0,min(width,a)),max(0,min(width,c))
    b,d=max(0,min(height,b)),max(0,min(height,d))
    if c<=a or d<=b:return None
    return [x+a*w/width,y+b*h/height,(c-a)*w/width,(d-b)*h/height]


class Timeline:
    def __init__(self, entries):
        if not isinstance(entries,list) or not entries:
            raise ValueError('Timeline must be a nonempty list of {at,state|model}')
        self.entries=sorted(entries,key=lambda e:e['at'])
        if any(not math.isfinite(e['at']) or e['at']<0 or not ('state' in e or 'model' in e) for e in self.entries):
            raise ValueError('Invalid timeline entry')
        self.times=[e['at'] for e in self.entries]

    def at(self,t):
        i=bisect_right(self.times,t+1e-8)-1
        if i<0:return {'state':{'agent':{'mode':'vision','status':'待命'},'highlights':[]}}
        entry=deepcopy(self.entries[i]);entry.pop('at')
        return entry


class RunReplay:
    """Source-aligned cache replay. Does not simulate model latency or claim new detections."""
    def __init__(self,folder,viewport,fps):
        self.folder=Path(folder)
        self.viewport=viewport
        self.fps=fps
        self.ocr=load(self.folder/'ocr-cache.json')
        if not self.ocr:raise ValueError('No recorded source frames')
        self.times=[r['source_ts'] for r in self.ocr]
        if self.times!=sorted(self.times):raise ValueError('Source cache is not sorted')
        self.ground=load(self.folder/'ground-cache.json')
        export=load(self.folder/'evaluation-export.json') if (self.folder/'evaluation-export.json').exists() else {}
        self.records=export.get('hint_records',[])
        related={r.get('track_id') for r in self.records}
        self.tracks=[tr for tr in export.get('tracks',[]) if tr.get('kind') in ('object','icon') or tr.get('track_id') in related]
        # All task labels come from the recorded request, not free model prose.
        pre=self.folder/'pre-video-state.json'
        state=load(pre) if pre.exists() else {}
        intents=state.get('intents',[])
        self.target=next((i.get('kind') for i in intents if i.get('kind')), '目标')
        if self.target=='目标':
            self.target=next((r.get('coarse_text') for r in self.records if r.get('coarse_text')), '目标')
        self.used_interpolation=False

    def _track_view(self,tr,t):
        views=sorted(tr.get('views',[]),key=lambda v:v['source_ts'])
        times=[v['source_ts'] for v in views]
        i=bisect_right(times,t+1e-8)-1
        if i<0:return None
        a=views[i]
        if abs(t-a['source_ts'])<.5/self.fps:
            return a
        # Only interpolate adjacent 2fps observations of the SAME track. Never
        # carry an old box across a missing sample, scene gap, or track switch.
        if i+1<len(views):
            b=views[i+1];gap=b['source_ts']-a['source_ts']
            if 0<gap<=.500001 and a.get('original_size')==b.get('original_size') and a.get('coordinate_space')=='original':
                k=(t-a['source_ts'])/gap
                if 0<=k<=1:
                    self.used_interpolation=True
                    return dict(a,box=[x+(y-x)*k for x,y in zip(a['box'],b['box'])],source_ts=t)
        return None

    def at(self,t):
        # Final records can contain future confirmations. Gate them on their
        # recorded source timestamp before changing either icons or box state.
        confirmed=[r for r in self.records if r.get('outcome')=='confirmed' and r.get('confirmed_source') is not None and float(r['confirmed_source'])<=t+1e-8]
        highlights=[]
        for tr in self.tracks:
            view=self._track_view(tr,t)
            if not view or view.get('coordinate_space')!='original':continue
            box=project(view['box'],view['original_size'],self.viewport)
            if not box:continue
            found=any(r.get('track_id')==tr['track_id'] for r in confirmed)
            highlights.append(dict(box=box,coordinate_space='hud',label=self.target,state='found' if found else 'maybe',source_ts=t,track_id=tr['track_id']))
        if not self.tracks:
            # Without tracks, a localization belongs only to its exact sampled
            # frame. No one-second held box is attached to later moving video.
            for result in self.ground:
                if abs(result['source_ts']-t)>=.5/self.fps:continue
                for i,obj in enumerate(result.get('objects',[])):
                    if not obj.get('accepted') or obj.get('coordinate_space')!='original':continue
                    box=project(obj['box'],obj.get('original_size',result.get('original_size')),self.viewport)
                    if box:highlights.append(dict(box=box,coordinate_space='hud',label=self.target,state='maybe',source_ts=t,track_id='ground-%s-%s'%(result['frame_id'],i)))
        candidate=any(g['source_ts']<=t and any(o.get('accepted') for o in g.get('objects',[])) for g in self.ground)
        task='已找到' if confirmed else '待确认' if candidate else '寻找中'
        reply='确认：'+self.target if confirmed else '留意'+self.target
        state=dict(coordinate_space='hud',source_ts=t,input_source='demo',highlights=highlights,
                   tasks=[dict(label=self.target,status=task)],agent=dict(mode='vision',status='完成' if confirmed else '待命',reply=reply,request_id=1,source='agent'))
        return {'state':state}


def demo_timeline(duration):
    scenes=load(ROOT/'dev/scenes.json')
    entries=[]
    for i,s in enumerate(scenes):
        right=s.get('right',[])
        persona=s.get('persona','eye')
        model=dict(mode='off' if persona=='off' else 'voice' if persona=='voice' else 'vision',
                   persona=persona,eye=s['eye'],input=next((r['st'] for r in right if r['icon'] in ('mic','kbd')),None),
                   task=next((k for k in ['maybe','found','seek','miss'] if any(task[2]==k for task in s.get('tasks',[]))),None),
                   demo=any(r['icon']=='demo' for r in right),hint=s.get('hint'),card=s.get('card'),
                   boxes=[dict(box=b[0],label=b[1],state=b[2]) for b in s.get('boxes',[])])
        entries.append(dict(at=i*duration/len(scenes),model=model,selection=s.get('card',{}).get('sel',0)))
    return Timeline(entries)


def read_frame(pipe,size):
    chunks=[]
    while size:
        b=pipe.read(size)
        if not b:
            if chunks:raise RuntimeError('Truncated decoded video frame')
            return None
        chunks.append(b);size-=len(b)
    return b''.join(chunks)


def paint(image,commands,font_path,fonts):
    draw=ImageDraw.Draw(image)
    # screen.js paints rectangles below its text widgets.
    for r in commands['rects']:
        x,y,w,h=[round(r[k]) for k in ('x','y','w','h')]
        if w>0 and h>0:draw.rectangle((x,y,x+w-1,y+h-1),fill=tuple(r['ink']))
    for r in commands['texts']:
        size=int(r['size'])
        if size not in fonts:fonts[size]=ImageFont.truetype(font_path,size)
        font=fonts[size]
        text=r['text']
        while text and draw.textlength(text,font=font)>r['w']:
            text=text[:-2]+'…' if len(text)>1 else ''
        # Clip native-style single-line text to its widget rectangle.
        tile=Image.new('RGBA',(max(1,round(r['w'])),max(1,round(r['h']))))
        ImageDraw.Draw(tile).text((0,0),text,font=font,fill=tuple(r['ink'])+(255,),anchor='lt')
        image.paste(tile,(round(r['x']),round(r['y'])),tile)


def export(args):
    started=time.monotonic()
    source=args.video.resolve();output=args.output.resolve()
    if source==output:raise ValueError('Output must not replace the source video')
    if output.exists():raise FileExistsError(output)
    if output.with_suffix('.json').exists():raise FileExistsError(output.with_suffix('.json'))
    if not Path(args.font).is_file():raise FileNotFoundError(args.font)
    if not all(shutil.which(name) for name in ('node','ffmpeg','ffprobe')):
        raise RuntimeError('node, ffmpeg and ffprobe are required')
    info=probe(source);video=next(s for s in info['streams'] if s['codec_type']=='video')
    fps=Fraction(video['avg_frame_rate']);duration=float(video.get('duration') or info['format']['duration'])
    if args.seconds is not None:duration=min(duration,args.seconds)
    if not math.isfinite(duration) or duration<=0:raise ValueError('Positive duration required')
    source_duration=duration
    tail=getattr(args,'tail_seconds',0)
    if not math.isfinite(tail) or not 0<=tail<=30:raise ValueError('Tail must be between 0 and 30 seconds')
    duration+=tail
    # The output uses a uniform frame clock. Check decoded timestamps so a VFR
    # file cannot silently be treated as a native-CFR source just because its
    # average frame rate matches its frame-count/duration quotient.
    frames=json.loads(subprocess.check_output([
        'ffprobe','-v','error','-select_streams','v:0','-show_entries',
        'frame=best_effort_timestamp_time','-of','json',str(source)]))['frames']
    pts=[float(f['best_effort_timestamp_time']) for f in frames]
    if any(abs(b-a-1/float(fps))>.002 for a,b in zip(pts,pts[1:])):
        raise ValueError('A constant-frame-rate source is required; normalize a copy first')
    viewport=geometry(int(video['width']),int(video['height']))
    if args.run_dir:timeline=RunReplay(args.run_dir,viewport,float(fps));kind='source-aligned cached inference replay'
    elif args.timeline:timeline=Timeline(load(args.timeline));kind='supplied HUD state timeline'
    else:timeline=demo_timeline(duration);kind='UI style fixture; annotations are synthetic'
    x,y,w,h=viewport
    output.parent.mkdir(parents=True,exist_ok=True)
    partial=output.with_name(output.stem+'.partial.mp4')
    if partial.exists():raise FileExistsError(partial)
    processes=[]
    output_log=output.with_suffix('.log')
    counts=0;max_widgets=0;hashes=[];fonts={};camera_path=None;camera_image=None;camera_frames=0
    with output_log.open('w') as log:
        try:
            decoder=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(source),'-t',str(duration),'-an','-vf',f'fps={fps},scale={w}:{h},pad=640:480:{x}:{y}:black,tpad=stop_mode=clone:stop_duration={tail}','-filter_threads','1','-f','rawvideo','-pix_fmt','rgb24','pipe:1'],stdout=subprocess.PIPE,stderr=log)
            processes.append(decoder)
            renderer=subprocess.Popen([shutil.which('node'),str(ROOT/'dev/video_hud.js')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True,bufsize=1)
            processes.append(renderer)
            scale=args.scale
            encoder=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','640x480','-r',str(fps),'-i','pipe:0','-threads','1','-i',str(source),'-map','0:v:0','-map','1:a?','-t',str(duration),'-vf',f'scale={640*scale}:{480*scale}:flags=neighbor','-filter_threads','1','-c:v','libx264','-preset','ultrafast','-crf','20','-threads','1','-c:a','aac','-b:a','128k','-pix_fmt','yuv420p','-movflags','+faststart',str(partial)],stdin=subprocess.PIPE,stderr=log)
            processes.append(encoder)
            total=math.ceil(duration*float(fps)-1e-6)
            for n in range(total):
                raw=read_frame(decoder.stdout,640*480*3)
                if raw is None:raise RuntimeError('Video ended before expected frame '+str(n))
                t=n/float(fps)
                entry=timeline.at(t)
                # Optional captured camera presentation: use the same analyzed
                # image as its boxes, at the recorded wall time, never backdate
                # understanding onto the source frame where it was discovered.
                frame_path=entry.pop('video_frame',None)
                renderer.stdin.write(json.dumps(dict(t=t,**entry),ensure_ascii=False)+'\n');renderer.stdin.flush()
                line=renderer.stdout.readline()
                if not line:raise RuntimeError('HUD renderer exited; see '+str(output_log))
                commands=json.loads(line);max_widgets=max(max_widgets,commands['widgets'])
                image=Image.frombytes('RGB',(640,480),raw)
                if frame_path:
                    if camera_path!=frame_path:
                        with Image.open(frame_path) as frame:
                            camera_image=Image.new('RGB',(640,480))
                            camera_image.paste(frame.convert('RGB').resize((w,h)),(x,y))
                        camera_path=frame_path
                    image=camera_image.copy();camera_frames+=1
                if args.monochrome:
                    green=ImageOps.grayscale(image).point(lambda p:round(p*.25))
                    zero=Image.new('L',image.size);image=Image.merge('RGB',(zero,green,zero))
                if commands['mode']!='vision':image=Image.new('RGB',image.size)
                paint(image,commands,args.font,fonts)
                # Small review label distinguishes synthetic styling from cached
                # inference playback without putting engineering logs in the UI.
                caption='原片结束 · 等待识别结果' if t>=source_duration else 'UI 样式演示' if args.demo_scenes else '离线结果回放'
                delay=entry.get('state',{}).get('video_delay_s',0)
                if delay>1.5:caption+=' · 回看 %.1f秒前'%delay
                if 12 not in fonts:fonts[12]=ImageFont.truetype(args.font,12)
                ImageDraw.Draw(image).text((32,464),caption,font=fonts[12],fill=(0,112,0),anchor='lt')
                if n in (0,total//2,total-1):image.save(output.with_name(output.stem+f'-{n:04d}.png'))
                if n%max(1,round(float(fps)))==0:
                    hashes.append(dict(t=t,sha256=hashlib.sha256(image.crop((240,180,400,320)).tobytes()).hexdigest()))
                encoder.stdin.write(image.tobytes());counts+=1
            encoder.stdin.close();renderer.stdin.close();decoder.stdout.close()
            for process in processes:
                if process.wait(timeout=30):raise RuntimeError('Export process failed; see '+str(output_log))
            rendered=probe(partial)
            stream=next(s for s in rendered['streams'] if s['codec_type']=='video')
            if int(stream['nb_frames'])!=counts:raise RuntimeError('Encoded frame count mismatch')
            if any(s['codec_type']=='audio' for s in info['streams']) and not any(s['codec_type']=='audio' for s in rendered['streams']):
                raise RuntimeError('Source audio was lost')
            manifest=dict(source=str(source),output=str(output),mode=kind,frames=counts,fps=str(fps),duration_s=duration,
                          source_duration_s=source_duration,waiting_tail_s=tail,
                          width=640*scale,height=480*scale,source_size=[video['width'],video['height']],viewport=list(viewport),max_widgets=max_widgets,
                          wall_s=round(time.monotonic()-started,3),audio_preserved=any(s['codec_type']=='audio' for s in rendered['streams']),
                          used_interpolation=getattr(timeline,'used_interpolation',False),world_samples=hashes,
                          recorded_camera_frames=camera_frames,
                          export_sources={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (Path(__file__),ROOT/'dev/video_hud.js')},
                          hud_sources={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'src/hud').glob('*.js')},
                          limitations=['Offline source-time replay does not measure realtime latency.','Only adjacent same-track observations up to 0.5s apart are interpolated; other missing positions are hidden.','Font rasterization uses local Noto CJK; glyph metrics may differ from SDK.'])
            partial.rename(output)
            output.with_suffix('.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
            print(json.dumps({k:v for k,v in manifest.items() if k not in ('hud_sources','export_sources','world_samples','limitations')},ensure_ascii=False))
            return manifest
        finally:
            for process in reversed(processes):
                if process.poll() is None:
                    process.terminate()
                    try:process.wait(timeout=5)
                    except subprocess.TimeoutExpired:process.kill();process.wait()
            if partial.exists():partial.unlink()


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--video',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--run-dir',type=Path)
    group.add_argument('--timeline',type=Path)
    group.add_argument('--demo-scenes',action='store_true')
    p.add_argument('--seconds',type=float)
    p.add_argument('--tail-seconds',type=float,default=0,help='Hold the final camera view while showing actual post-video results')
    p.add_argument('--scale',type=int,choices=(1,2),default=1)
    p.add_argument('--monochrome',action='store_true',help='SDK-style dim green world; default preserves source colors')
    p.add_argument('--font',default=FONT)
    return p


if __name__=='__main__':export(parser().parse_args())
