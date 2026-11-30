"""Isolated HUD fixture: no model, camera, GPU, or external requests."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import json,time,base64,re,io
from PIL import Image,ImageOps,ImageDraw
# Decode the design's licensed street still once, not once per HUD animation frame.
html=(Path(__file__).resolve().parents[1]/'SPEC/design.html').read_text()
encoded=re.search(r'data:image/jpeg;base64,([^"\s)]+)',html).group(1)
photo=Image.open(io.BytesIO(base64.b64decode(encoded))).convert('RGB').resize((320,180))
gray=ImageOps.grayscale(photo)
black=Image.new('L',gray.size,0)
green=Image.merge('RGB',(black,gray,black))
buf=io.BytesIO();green.save(buf,'PNG');CAMERA=base64.b64encode(buf.getvalue()).decode()

SCENES=json.loads(Path(__file__).with_name('scenes.json').read_text())
index=0
state={}
events=[]
stream_started=None
def camera():
 if stream_started is None:
  return dict(frame_id=1,source_ts=12,received=1,png=CAMERA,highlights=state['highlights'])
 n=int((time.monotonic()-stream_started)/.5)+1
 im=Image.new('RGB',(320,180),(0,96+(n%32)*4,0))
 draw=ImageDraw.Draw(im);draw.text((12,12),'FRAME %03d'%n,fill=(0,255,0))
 # Seven binary bars allow the actual displayed ID to be read from pixels.
 for bit in range(7):draw.rectangle((20+bit*40,80,39+bit*40,119),fill=(0,240 if n&(1<<bit) else 32,0))
 buf=io.BytesIO();im.save(buf,'PNG')
 return dict(frame_id=n,source_ts=n*.5,received=n,png=base64.b64encode(buf.getvalue()).decode(),highlights=state['highlights'])
def scene(i):
 global index,state
 index=i;s=SCENES[i];card=s.get('card',{});eye=s['eye'];mode={'off':'off','voice':'voice'}.get(s.get('persona'),'vision')
 state=dict(coordinate_space='hud',status='live',input_source='demo' if any(r['icon']=='demo' for r in s.get('right',[])) else 'camera',source_ts=12,last_received=time.time(),agent=dict(status={'standby':'待命','busy':'处理中','ask':'待确认','done':'完成','error':'异常','off':'待命'}[eye],mode=mode,reply=card.get('hero',card.get('title','')),options=card.get('opts',[]),selected_index=card.get('sel',0),request_id=i+1,source={'mic':'voice','kbd':'text','task':'task'}.get(card.get('icon'),'agent'),emphasis='hero' if 'hero' in card else None,dim=card.get('dim',False),error='injected' if i==11 else None,fallback=False,injected=i==11),voice=dict(state='idle',text='',error=None,injected=False),tasks=[dict(id=n,label=t[1],status=t[2]) for n,t in enumerate(s.get('tasks',[]))],highlights=[dict(box=b[0],label=b[1],state=b[2]) for b in s.get('boxes',[])],alert=None,fixture=i+1)
 for r in s.get('right',[]):
  if r['icon']=='mic':state['voice']['state']={'rec':'recording','asr':'recognizing'}[r['st']]
 if i==7:state['keyboard_active']=True
 if i==13:state['connected']=False
scene(0)
class Handler(BaseHTTPRequestHandler):
 def send(self,data,code=200):
  raw=json.dumps(data,ensure_ascii=False).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
 def do_GET(self):
  if self.path=='/state':state['last_received']=time.time();return self.send(state)
  if self.path=='/camera':return self.send(camera())
  if self.path=='/dev/status':return self.send(dict(scene=index+1,state=state,events=events))
  self.send({},404)
 def do_POST(self):
  global stream_started
  body=self.rfile.read(int(self.headers.get('Content-Length',0)));data={} if self.path=='/voice' else json.loads(body or '{}');events.append(dict(route=self.path,body=data,bytes=len(body)))
  if self.path=='/dev/stream':
   scene(6);state['agent']['status']='待命';state['voice']['state']='recording';stream_started=time.monotonic()
  elif self.path=='/dev/scene':scene(int(data['scene'])-1)
  elif self.path=='/dev/state':state.update(data)
  elif self.path=='/mode':state['agent']['mode']=data['mode']
  elif self.path=='/voice/start':state['voice']['state']='recording'
  elif self.path=='/voice':state['voice'].update(state='idle' if body else 'error',text='测试语音' if body else '',error=None if body else 'empty PCM')
  elif self.path=='/command':state['agent'].update(reply=data['text'],source=data.get('source','text'),options=[],request_id=state['agent']['request_id']+1)
  elif self.path not in ['/displayed','/camera-displayed']:return self.send({},404)
  self.send(dict(ok=True))
if __name__=='__main__':
 import argparse,threading
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--play',action='store_true',help='按设计稿顺序播放 14 场景')
 parser.add_argument('--interval',type=float,default=3)
 parser.add_argument('--port',type=int,default=18766)
 args=parser.parse_args()
 if args.play:
  def play():
   for i in range(1,14):time.sleep(max(.5,args.interval));scene(i)
  threading.Thread(target=play,daemon=True).start()
 ThreadingHTTPServer(('127.0.0.1',args.port),Handler).serve_forever()
