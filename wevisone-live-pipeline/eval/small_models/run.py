import modal,json,pathlib,time,os
HERE=pathlib.Path(__file__).parent
app=modal.App('irisview-small-models')
vol=modal.Volume.from_name('irisview-small-models-cache',create_if_missing=True)
base=(modal.Image.debian_slim(python_version='3.11').apt_install('libgl1','libglib2.0-0','git')
 .pip_install('torch==2.6.0','torchvision==0.21.0',index_url='https://download.pytorch.org/whl/cpu')
 .pip_install('rapidocr_onnxruntime==1.4.4','onnxruntime==1.20.1','numpy==1.26.4','opencv-python-headless==4.10.0.84','transformers==4.51.3','ultralytics==8.3.221','sentencepiece==0.2.0','ftfy==6.3.1','regex==2024.11.6','git+https://github.com/openai/CLIP.git@a1d071733d7111c9c014f024669f959182114e33')
 .pip_install('git+https://github.com/ultralytics/mobileclip.git@822afa7a8c4c14547e3bf1d325b8ea8bc3c0470c')
 .env({'HF_HOME':'/cache/hf','OMP_NUM_THREADS':'2','YOLO_CONFIG_DIR':'/cache/yolo'}) )
@app.function(image=base,cpu=(2,2),memory=(8192,8192),timeout=600,max_containers=1,min_containers=0,scaledown_window=2,volumes={'/cache':vol},retries=0)
def cache_models(test_config):
 import os,traceback,urllib.request
 from huggingface_hub import snapshot_download
 out={};os.makedirs('/cache/models',exist_ok=True);os.chdir('/cache/models')
 for key,repo in [('qwen','Qwen/Qwen3-0.6B'),('clip','OFA-Sys/chinese-clip-vit-base-patch16')]:
  try:
   p=snapshot_download(repo,revision={'qwen':'c1899de289a04d12100db370d81485cdf75e47ca','clip':'36e679e65c2a2fead755ae21162091293ad37834'}[key],ignore_patterns=['*.h5','*.msgpack','onnx/*']);out[key]={'path':p,'revision':p.split('/')[-1]}
  except Exception:out[key]={'error':traceback.format_exc()}
 try:
  from ultralytics import YOLOE
  m=YOLOE('yoloe-11s-seg.pt');m.set_classes(test_config['detector_prompts']);out['detector']={'weights':'yoloe-11s-seg.pt','ready':True}
 except Exception:out['detector']={'error':traceback.format_exc()}
 vol.commit();return out

def evaluate_impl(cpu,videos,records,taxonomy,limit,server=False,classify=False,test_config=None):
 import cv2,numpy as np,traceback,statistics,importlib.metadata,base64,torch
 from rapidocr_onnxruntime import RapidOCR
 start=time.monotonic();deadline=start+limit;torch.set_num_threads(cpu);cv2.setNumThreads(cpu)
 original_checkpoint=json.loads(pathlib.Path(f'/cache/result-{cpu}.json').read_text()) if server and pathlib.Path(f'/cache/result-{cpu}.json').exists() else {}
 result={'cpu':cpu,'versions':{},'ocr':[],'classification':[],'detector':[],'errors':[],'samples':{},'descriptor':[]}
 for row in records:
  tic=time.perf_counter();hits=[k for k,v in taxonomy.items() if any(d.lower() in row['text'].lower() for d in v['descriptors'])];result['descriptor'].append({'id':row['id'],'prediction':hits[0] if hits else '未知','hits':hits,'seconds':time.perf_counter()-tic})
 for p in ['torch','transformers','ultralytics','rapidocr_onnxruntime','onnxruntime','numpy','opencv-python','opencv-python-headless','huggingface-hub']:
  result['versions'][p]=importlib.metadata.version(p)
 result['versions']['cv2_imported']=cv2.__version__
 import hashlib,rapidocr_onnxruntime
 result['source_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in videos.items()}
 result['hardware']={'cpu_model':next((x.split(':',1)[1].strip() for x in pathlib.Path('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name')),'unknown'),'note':'this supplemental call only; original calls did not record host CPU'}
 result['model_sha256']={}
 for path in list(pathlib.Path(rapidocr_onnxruntime.__file__).parent.rglob('*.onnx'))+list(pathlib.Path('/cache/models').glob('*')):
  if path.is_file():
   h=hashlib.sha256()
   with path.open('rb') as stream:
    for chunk in iter(lambda:stream.read(1048576),b''):h.update(chunk)
   result['model_sha256'][str(path)]=h.hexdigest()
 def save():
  result['elapsed_s']=time.monotonic()-start
  pathlib.Path('/cache/'+('class-' if classify else 'server-' if server else '')+f'result-{cpu}.json').write_text(json.dumps(result,ensure_ascii=False));vol.commit()
 def frames(data,step):
  path='/tmp/video.mp4';open(path,'wb').write(data);c=cv2.VideoCapture(path);fps=c.get(cv2.CAP_PROP_FPS);n=int(c.get(cv2.CAP_PROP_FRAME_COUNT));out=[]
  for t in np.arange(0,n/fps,step):
   c.set(cv2.CAP_PROP_POS_MSEC,float(t)*1000);ok,im=c.read()
   if ok:out.append((float(t),im))
  c.release();return out
 main=frames(videos['main'],test_config['main_step']); neg={k:frames(v,test_config['negative_step']) for k,v in videos.items() if k!='main'}
 result['frame_counts']={'main':len(main),**{k:len(v) for k,v in neg.items()}}
 extra={}
 if server:
  from huggingface_hub import hf_hub_download
  extra['rec_model_path']=hf_hub_download('SWHL/RapidOCR','PP-OCRv4/ch_PP-OCRv4_rec_server_infer.onnx',revision='1cfba2e90fc938db55889873735088de210cc173')
  result['server_rec']={'revision':'1cfba2e90fc938db55889873735088de210cc173','sha256':hashlib.sha256(pathlib.Path(extra['rec_model_path']).read_bytes()).hexdigest()};vol.commit()
 engine=RapidOCR(intra_op_num_threads=cpu,inter_op_num_threads=1,det_limit_side_len=1920,det_limit_type="max",**extra)
 allocr={}
 for cfg in ([] if classify else ['server_rec1920'] if server else ['960','1920','tiles2x2','tiles3x2']):
  print('OCR_CONFIG',cpu,cfg,round(time.monotonic()-start,1),flush=True)
  for source,fs in [('main',main),*neg.items()]:
   for ts,im in fs:
    if time.monotonic()>deadline-(10 if server else 650):break
    h,w=im.shape[:2];tic=time.monotonic();chunks=[]
    if cfg=='960':chunks=[(cv2.resize(im,(960,540)),0,0,w/960,h/540)]
    elif cfg in ['1920','server_rec1920']:chunks=[(im,0,0,1,1)]
    else:
     nx=2 if cfg=='tiles2x2' else 3;ny=2;cw=int(w/nx*1.2);ch=int(h/ny*1.2)
     for y in np.linspace(0,h-ch,ny).astype(int):
      for x in np.linspace(0,w-cw,nx).astype(int):chunks.append((im[y:y+ch,x:x+cw],int(x),int(y),1,1))
    found=[]
    for crop,x,y,sx,sy in chunks:
     raw,_=engine(crop)
     for box,text,conf in raw or []:found.append({'text':text,'confidence':float(conf),'box':[[float(a*sx+x),float(b*sy+y)] for a,b in box]})
    row={'config':cfg,'source':source,'ts':ts,'seconds':time.monotonic()-tic,'items':found};result['ocr'].append(row)
    if server and len(result['ocr'])%10==0:print('SERVER_PROGRESS',cpu,source,ts,round(row['seconds'],3),flush=True);save()
    if cfg=='1920' and source=='main':allocr[ts]=found
   save()
  save()
 print('OCR_DONE',cpu,len(result['ocr']),round(time.monotonic()-start,1),flush=True)
 if server:
  from transformers import AutoTokenizer,AutoModelForCausalLM
  tok=AutoTokenizer.from_pretrained('Qwen/Qwen3-0.6B',revision='c1899de289a04d12100db370d81485cdf75e47ca',local_files_only=True);model=AutoModelForCausalLM.from_pretrained('Qwen/Qwen3-0.6B',revision='c1899de289a04d12100db370d81485cdf75e47ca',local_files_only=True,torch_dtype=torch.float32).eval()
  result['probes']=[]
  for row in records:
   if not str(row['id']).startswith('probe_'):continue
   tic=time.monotonic();prompt=tok.apply_chat_template([{'role':'user','content':'将店招文字分类，只输出JSON {"category":"类别"}。类别：'+ '、'.join(taxonomy)+'。文字：'+row['text']}],tokenize=False,add_generation_prompt=True,enable_thinking=False);inp=tok(prompt,return_tensors='pt')
   with torch.inference_mode():out=model.generate(**inp,max_new_tokens=28,do_sample=False)
   result['probes'].append({'id':row['id'],'text':row['text'],'label':row['human_label'],'qwen_raw':tok.decode(out[0][inp.input_ids.shape[1]:],skip_special_tokens=True),'seconds':time.monotonic()-tic})
  del model
  # Complete the negative-video OCR proposal route using the original mobile OCR checkpoints.
  from ultralytics import YOLOE
  os.chdir('/cache/models');det=YOLOE('yoloe-11s-seg.pt');det.set_classes(test_config['detector_prompts'])
  original=original_checkpoint
  for source,fs in neg.items():
   for ts,im in fs:
    found=next((x['items'] for x in original.get('ocr',[]) if x['config']=='1920' and x['source']==source and x['ts']==ts),[]);items=[];tic=time.monotonic();count=0
    for item in found:
     if not any(s in item['text'] for s in ['区','P','↑','出口','方向','←','→']):continue
     b=np.array(item['box']);x1,y1=b.min(0);x2,y2=b.max(0);pad=max(y2-y1,20);x1=max(0,int(x1-pad*2));y1=max(0,int(y1-pad));x2=min(im.shape[1],int(x2+pad*2));y2=min(im.shape[0],int(y2+pad));crop=im[y1:y2,x1:x2];count+=1
     pred=det.predict(crop,device='cpu',conf=.1,imgsz=960,verbose=False)[0]
     for b in pred.boxes:
      a=b.xyxy[0].tolist();items.append({'box':[a[0]+x1,a[1]+y1,a[2]+x1,a[3]+y1],'confidence':float(b.conf[0]),'label':det.names[int(b.cls[0])]})
    result['detector'].append({'source':source,'ts':ts,'mode':'ocr_proposal','seconds':time.monotonic()-tic,'items':items,'proposal_count':count,'supplemental':True})
  if cpu==4:
   detections=[(row['source'],row['ts'],item) for row in original.get('detector',[])+result['detector'] if row['source']!='main' for item in row['items']]
   if detections:
    sheet=np.full((((len(detections)+1)//2)*240,2*600,3),255,dtype=np.uint8)
    for n,(source,ts,item) in enumerate(detections):
     im=next(v for t,v in neg[source] if t==ts);x1,y1,x2,y2=map(int,item['box']);pad=20;crop=im[max(0,y1-pad):min(im.shape[0],y2+pad),max(0,x1-pad):min(im.shape[1],x2+pad)];y=(n//2)*240;x=(n%2)*600;sheet[y+30:y+230,x:x+590]=cv2.resize(crop,(590,200));cv2.putText(sheet,f'{source} {ts:g}s {item["confidence"]:.3f}',(x+5,y+22),0,.6,(0,0,0),1)
    ok,b=cv2.imencode('.jpg',sheet,[cv2.IMWRITE_JPEG_QUALITY,90]);result['samples']['negative-detections']=base64.b64encode(b).decode()
  for ts in test_config['icon_review_times']:
   im=next(v for t,v in main if t==ts).copy()
   for row in original.get('ocr',[]):
    if row['source']=='main' and row['config']=='1920' and row['ts']==ts:
     for item in row['items']:cv2.polylines(im,[np.array(item['box']).astype(int)],True,(0,255,0),2)
   for row in original.get('detector',[]):
    if row['source']=='main' and row['ts']==ts:
     for item in row['items']:
      x1,y1,x2,y2=map(int,item['box']);cv2.rectangle(im,(x1,y1),(x2,y2),(0,0,255),2)
   cv2.putText(im,f'{ts:g}s CPU {cpu}',(20,50),0,1,(255,255,0),2);ok,b=cv2.imencode('.jpg',im,[cv2.IMWRITE_JPEG_QUALITY,80]);result['samples']['review-'+str(ts)]=base64.b64encode(b).decode()
  save();return result
 # classify text: independent fresh prompt per item
 try:
  from transformers import AutoTokenizer,AutoModelForCausalLM
  tok=AutoTokenizer.from_pretrained('Qwen/Qwen3-0.6B',revision='c1899de289a04d12100db370d81485cdf75e47ca',local_files_only=True);model=AutoModelForCausalLM.from_pretrained('Qwen/Qwen3-0.6B',revision='c1899de289a04d12100db370d81485cdf75e47ca',local_files_only=True,torch_dtype=torch.float32).eval()
  for row in records:
   if time.monotonic()>deadline-350:break
   text=row['text'];hits=[k for k,v in taxonomy.items() if any(d.lower() in text.lower() for d in v['descriptors'])]
   tic=time.monotonic();prompt=tok.apply_chat_template([{'role':'user','content':'将店招文字分类，只输出JSON {"category":"类别"}。类别：'+ '、'.join(taxonomy)+'。文字：'+text}],tokenize=False,add_generation_prompt=True,enable_thinking=False);inp=tok(prompt,return_tensors='pt')
   with torch.inference_mode():out=model.generate(**inp,max_new_tokens=28,do_sample=False)
   result['classification'].append({'id':row['id'],'text':text,'descriptors':hits,'qwen_raw':tok.decode(out[0][inp.input_ids.shape[1]:],skip_special_tokens=True),'seconds':time.monotonic()-tic})
   save()
  del model
 except Exception:result['errors'].append({'stage':'qwen','trace':traceback.format_exc()})
 print('QWEN_DONE',cpu,len(result['classification']),round(time.monotonic()-start,1),flush=True)
 # image classification with original-resolution crop reconstructed from best-view timestamp
 try:
  from transformers import ChineseCLIPProcessor,ChineseCLIPModel
  from PIL import Image
  proc=ChineseCLIPProcessor.from_pretrained('OFA-Sys/chinese-clip-vit-base-patch16',revision='36e679e65c2a2fead755ae21162091293ad37834',local_files_only=True);clip=ChineseCLIPModel.from_pretrained('OFA-Sys/chinese-clip-vit-base-patch16',revision='36e679e65c2a2fead755ae21162091293ad37834',local_files_only=True).eval()
  labels=list(taxonomy);prompts=[v['definition']+'的招牌或标识' for v in taxonomy.values()]
  for row in records:
   if time.monotonic()>deadline-200:break
   if not row['view']:continue
   ts,box,_=row['view'];im=min(main,key=lambda v:abs(v[0]-ts))[1];x1,y1,x2,y2=[int(v*2) for v in json.loads(box)];crop=im[max(0,y1):y2,max(0,x1):x2]
   if not crop.size:continue
   tic=time.monotonic();inp=proc(text=prompts,images=Image.fromarray(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB)),return_tensors='pt',padding=True)
   with torch.inference_mode():scores=clip(**inp).logits_per_image[0].softmax(dim=-1).tolist()
   result.setdefault('clip',[]).append({'id':row['id'],'prediction':labels[int(np.argmax(scores))],'scores':dict(zip(labels,scores)),'seconds':time.monotonic()-tic});save()
 except Exception:result['errors'].append({'stage':'clip','trace':traceback.format_exc()})
 if classify:save();return result
 try:
  print('DETECTOR_START',cpu,round(time.monotonic()-start,1),flush=True)
  from ultralytics import YOLOE
  os.chdir('/cache/models');det=YOLOE('yoloe-11s-seg.pt');det.set_classes(test_config['detector_prompts'])
  for source,fs in [('main',main),*neg.items()]:
   for ts,im in fs:
    if time.monotonic()>deadline-10:break
    # full frame; OCR-derived sign proposals use only generic direction/parking terms
    crops=[('full',im,0,0)]
    if source=='main':
     for item in allocr.get(ts,[]):
      if any(s in item['text'] for s in ['区','P','↑','出口','方向','←','→']):
       b=np.array(item['box']);x1,y1=b.min(0);x2,y2=b.max(0);pad=max(y2-y1,20);x1=max(0,int(x1-pad*2));y1=max(0,int(y1-pad));x2=min(im.shape[1],int(x2+pad*2));y2=min(im.shape[0],int(y2+pad));crops.append(('ocr_proposal',im[y1:y2,x1:x2],x1,y1))
    for mode,crop,x,y in crops:
     tic=time.monotonic();pred=det.predict(crop,device='cpu',conf=.1,imgsz=960,verbose=False)[0];items=[]
     for b in pred.boxes:
      coords=b.xyxy[0].tolist();coords=[coords[0]+x,coords[1]+y,coords[2]+x,coords[3]+y];items.append({'box':coords,'confidence':float(b.conf[0]),'label':det.names[int(b.cls[0])]})
     result['detector'].append({'source':source,'ts':ts,'mode':mode,'seconds':time.monotonic()-tic,'items':items})
    save()
 except Exception:result['errors'].append({'stage':'detector','trace':traceback.format_exc()})
 # a few evidence frames annotated with measured OCR/detector only
 for ts in test_config['evidence_times']:
  im=min(main,key=lambda z:abs(z[0]-ts))[1].copy()
  for item in allocr.get(ts,[]):
   pts=np.array(item['box']).astype(int);cv2.polylines(im,[pts],True,(0,255,0),2);cv2.putText(im,str(allocr.get(ts,[]).index(item)+1),(int(pts[0][0]),max(15,int(pts[0][1]))),0,.6,(0,255,0),2)
  for row in result['detector']:
   if row['source']=='main' and row['ts']==ts:
    for item in row['items']:
     x1,y1,x2,y2=map(int,item['box']);cv2.rectangle(im,(x1,y1),(x2,y2),(0,0,255),2);cv2.putText(im,item['label'],(x1,max(15,y1)),0,.6,(0,0,255),2)
  ok,b=cv2.imencode('.jpg',im,[cv2.IMWRITE_JPEG_QUALITY,75]);result['samples'][str(ts)]=base64.b64encode(b).decode()
 if cpu==4:
  keys=sorted(set((x['source'],x['ts']) for x in result['detector'] if x['items']))
  if keys:
   sheet=np.full((((len(keys)+3)//4)*300,4*480,3),255,dtype=np.uint8)
   for n,(source,ts) in enumerate(keys):
    im=next(v for t,v in (main if source=='main' else neg[source]) if t==ts).copy()
    for row in result['detector']:
     if row['source']==source and row['ts']==ts:
      for item in row['items']:
       x1,y1,x2,y2=map(int,item['box']);cv2.rectangle(im,(x1,y1),(x2,y2),(0,0,255),3)
    tile=cv2.resize(im,(480,270));y=(n//4)*300;x=(n%4)*480;sheet[y+30:y+300,x:x+480]=tile;cv2.putText(sheet,f'{source} {ts:g}s',(x+5,y+22),0,.6,(0,0,0),1)
   ok,b=cv2.imencode('.jpg',sheet,[cv2.IMWRITE_JPEG_QUALITY,85]);result['samples']['detector-contact']=base64.b64encode(b).decode()
 if cpu==4:
  sheet=np.full((6*190,6*250,3),255,dtype=np.uint8)
  for n,row in enumerate(records):
   if not row['view']:continue
   ts,box,_=row['view'];im=min(main,key=lambda v:abs(v[0]-ts))[1];x1,y1,x2,y2=[int(v*2) for v in json.loads(box)];crop=im[max(0,y1):y2,max(0,x1):x2]
   if not crop.size:continue
   crop=cv2.resize(crop,(240,150));y=(n//6)*190;x=(n%6)*250;sheet[y+25:y+175,x:x+240]=crop;cv2.putText(sheet,str(row['id']),(x+4,y+20),0,.6,(0,0,0),1)
  ok,b=cv2.imencode('.jpg',sheet,[cv2.IMWRITE_JPEG_QUALITY,85]);result['samples']['a2-contact']=base64.b64encode(b).decode()
 save();return result

@app.function(image=base,cpu=(2,2),memory=(8192,8192),timeout=1800,max_containers=1,min_containers=0,scaledown_window=2,volumes={'/cache':vol},retries=0)
def eval2(v,r,t,server=False,test_config=None):return evaluate_impl(2,v,r,t,850 if server else 1720,server,test_config=test_config)
@app.function(image=base,cpu=(4,4),memory=(8192,8192),timeout=1800,max_containers=1,min_containers=0,scaledown_window=2,volumes={'/cache':vol},retries=0)
def eval4(v,r,t,server=False,test_config=None):return evaluate_impl(4,v,r,t,850 if server else 1720,server,test_config=test_config)
@app.function(image=base,cpu=(2,2),memory=(8192,8192),timeout=600,max_containers=1,min_containers=0,scaledown_window=2,volumes={'/cache':vol},retries=0)
def classify2(v,r,t,server=False,test_config=None):return evaluate_impl(2,v,r,t,550,classify=True,test_config=test_config)
def recrop_impl(cpu,videos,records,taxonomy,simple=False):
 import torch,cv2,numpy as np,base64
 from transformers import ChineseCLIPProcessor,ChineseCLIPModel
 from PIL import Image
 torch.set_num_threads(cpu);cv2.setNumThreads(cpu);tic=time.monotonic()
 proc=ChineseCLIPProcessor.from_pretrained('OFA-Sys/chinese-clip-vit-base-patch16',revision='36e679e65c2a2fead755ae21162091293ad37834',local_files_only=True);model=ChineseCLIPModel.from_pretrained('OFA-Sys/chinese-clip-vit-base-patch16',revision='36e679e65c2a2fead755ae21162091293ad37834',local_files_only=True).eval()
 open('/tmp/exact.mp4','wb').write(videos['main']);cap=cv2.VideoCapture('/tmp/exact.mp4');labels=list(taxonomy);prompts=[v['definition']+'的招牌或标识' for v in taxonomy.values()];out=[];sheet=np.full((6*190,6*250,3),255,dtype=np.uint8)
 text_setup=0
 if simple:
  prompts=[k+'的招牌' for k in labels];begin=time.monotonic();text_inputs=proc(text=prompts,return_tensors='pt',padding=True)
  with torch.inference_mode():text_features=torch.nn.functional.normalize(model.get_text_features(**text_inputs),dim=-1)
  text_setup=time.monotonic()-begin
 for n,row in enumerate(records):
  ts,box,_=row['view'];cap.set(cv2.CAP_PROP_POS_MSEC,ts*1000);ok,im=cap.read()
  if not ok:raise RuntimeError(f'No exact frame {ts}')
  x1,y1,x2,y2=[v*2 for v in json.loads(box)];w=x2-x1;h=y2-y1;expanded=[max(0,x1-max(12,w*.2)),max(0,y1-max(12,h*.3)),min(im.shape[1],x2+max(12,w*.2)),min(im.shape[0],y2+max(24,h*.7))];pil=Image.fromarray(cv2.cvtColor(im,cv2.COLOR_BGR2RGB)).crop(tuple(expanded));crop=cv2.cvtColor(np.array(pil),cv2.COLOR_RGB2BGR);begin=time.monotonic();inp=proc(images=pil,return_tensors='pt') if simple else proc(text=prompts,images=pil,return_tensors='pt',padding=True)
  with torch.inference_mode():
   if simple:
    image_features=torch.nn.functional.normalize(model.get_image_features(**inp),dim=-1);scores=(model.logit_scale.exp()*image_features@text_features.T)[0].softmax(dim=-1).tolist()
   else:scores=model(**inp).logits_per_image[0].softmax(dim=-1).tolist()
  out.append({'id':row['id'],'prediction':labels[int(np.argmax(scores))],'scores':dict(zip(labels,scores)),'seconds':time.monotonic()-begin,'source_ts':ts,'box':json.loads(box),'expanded_box':expanded,'view_method':'exact understanding time/box with crop_job padding, reconstructed original pixels'})
  y=(n//6)*190;x=(n%6)*250;sheet[y+25:y+175,x:x+240]=cv2.resize(crop,(240,150));cv2.putText(sheet,str(row['id']),(x+4,y+20),0,.6,(0,0,0),1)
 cap.release();ok,b=cv2.imencode('.jpg',sheet,[cv2.IMWRITE_JPEG_QUALITY,85]);return {'cpu':cpu,'clip':out,'elapsed_s':time.monotonic()-tic,'text_encode_setup_s':text_setup,'template':'类别+的招牌；文本嵌入一次缓存' if simple else 'taxonomy定义+的招牌或标识；逐图重编码文本','samples':{} if simple else {'a2-contact-exact':base64.b64encode(b).decode()}}
@app.function(image=base,cpu=(2,2),memory=(8192,8192),timeout=600,max_containers=1,min_containers=0,scaledown_window=2,volumes={'/cache':vol},retries=0)
def clip2(v,r,t,server=False,test_config=None):return recrop_impl(2,v,r,t)
@app.function(image=base,cpu=(4,4),memory=(8192,8192),timeout=600,max_containers=1,min_containers=0,scaledown_window=2,volumes={'/cache':vol},retries=0)
def clip4(v,r,t,server=False,test_config=None):return recrop_impl(4,v,r,t)

def board_impl(cpu,videos,test_config):
 import cv2,numpy as np,torch,base64
 from ultralytics import YOLOE
 torch.set_num_threads(cpu);cv2.setNumThreads(cpu);start=time.monotonic();os.chdir('/cache/models');model=YOLOE('yoloe-11s-seg.pt');model.set_classes(test_config['detector_prompts']);original=json.loads(pathlib.Path(f'/cache/result-{cpu}.json').read_text());ocr={(r['source'],r['ts']):r['items'] for r in original['ocr'] if r['config']=='1920'};result={'cpu':cpu,'detector':[],'samples':{}};tiles=[]
 def bounds(item):
  b=np.array(item['box']);a=b.min(0);z=b.max(0);return [*a,*z]
 def iou(a,b):
  v=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]));return v/max(1,(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-v)
 for source,data in videos.items():
  open('/tmp/boards.mp4','wb').write(data);cap=cv2.VideoCapture('/tmp/boards.mp4');step=test_config['main_step'] if source=='main' else test_config['negative_step'];duration=cap.get(cv2.CAP_PROP_FRAME_COUNT)/cap.get(cv2.CAP_PROP_FPS)
  for ts in np.arange(0,duration,step):
   cap.set(cv2.CAP_PROP_POS_MSEC,float(ts)*1000);ok,im=cap.read()
   if not ok:continue
   tic=time.monotonic();items=ocr.get((source,float(ts)),[]);boxes=[bounds(x) for x in items];props=[]
   for j,item in sorted(enumerate(items),key=lambda x:-x[1]['confidence']):
    if not any(s in item['text'] for s in ['区','P','↑','出口','方向','←','→']):continue
    a=boxes[j];h=max(a[3]-a[1],12);cx=(a[0]+a[2])/2;cy=(a[1]+a[3])/2;group=[b for b in boxes if abs((b[1]+b[3])/2-cy)<=2*h and abs((b[0]+b[2])/2-cx)<=20*h];x1=min(b[0] for b in group);y1=min(b[1] for b in group);x2=max(b[2] for b in group);y2=max(b[3] for b in group);p=[max(0,int(x1-h)),max(0,int(y1-h)),min(im.shape[1],int(x2+h)),min(im.shape[0],int(y2+h))]
    if all(iou(p,q)<.7 for q in props):props.append(p)
    if len(props)>=5:break
   detections=[]
   for x1,y1,x2,y2 in props:
    pred=model.predict(im[y1:y2,x1:x2],device='cpu',conf=.1,imgsz=960,verbose=False)[0]
    for box in pred.boxes:
     a=box.xyxy[0].tolist();detections.append({'box':[a[0]+x1,a[1]+y1,a[2]+x1,a[3]+y1],'confidence':float(box.conf[0]),'label':model.names[int(box.cls[0])]})
   result['detector'].append({'source':source,'ts':float(ts),'mode':'ocr_board','seconds':time.monotonic()-tic,'items':detections,'proposals':props})
   if source=='main' and float(ts) in test_config['icon_review_times']:
    out=im.copy()
    for item in items:cv2.polylines(out,[np.array(item['box']).astype(int)],True,(0,255,0),2)
    others=[i for row in original['detector'] if row['source']==source and row['ts']==ts for i in row['items']]
    for item in others+detections:
     x1,y1,x2,y2=map(int,item['box']);cv2.rectangle(out,(x1,y1),(x2,y2),(0,0,255),2)
    for x1,y1,x2,y2 in props:cv2.rectangle(out,(x1,y1),(x2,y2),(255,150,0),1)
    ok,b=cv2.imencode('.jpg',out,[cv2.IMWRITE_JPEG_QUALITY,80]);result['samples']['board-'+str(float(ts))]=base64.b64encode(b).decode()
   if detections:
    out=im.copy()
    for item in detections:
     x1,y1,x2,y2=map(int,item['box']);cv2.rectangle(out,(x1,y1),(x2,y2),(0,0,255),3)
    tile=np.full((300,480,3),255,dtype=np.uint8);tile[30:]=cv2.resize(out,(480,270));cv2.putText(tile,f'{source} {ts:g}s',(5,22),0,.6,(0,0,0),1);tiles.append(tile)
  cap.release();print('BOARD_SOURCE_DONE',cpu,source,round(time.monotonic()-start,1),flush=True)
 if tiles:
  sheet=np.full((((len(tiles)+3)//4)*300,1920,3),255,dtype=np.uint8)
  for n,tile in enumerate(tiles):sheet[n//4*300:n//4*300+300,n%4*480:n%4*480+480]=tile
  ok,b=cv2.imencode('.jpg',sheet,[cv2.IMWRITE_JPEG_QUALITY,85]);result['samples']['board-contact']=base64.b64encode(b).decode()
 result['elapsed_s']=time.monotonic()-start;return result
@app.function(image=base,cpu=(2,2),memory=(8192,8192),timeout=600,max_containers=1,min_containers=0,scaledown_window=2,volumes={'/cache':vol},retries=0)
def board2(v,r,t,server=False,test_config=None):return board_impl(2,v,test_config)
@app.function(image=base,cpu=(4,4),memory=(8192,8192),timeout=600,max_containers=1,min_containers=0,scaledown_window=2,volumes={'/cache':vol},retries=0)
def board4(v,r,t,server=False,test_config=None):return board_impl(4,v,test_config)

def native_impl(cpu,videos,test_config):
 import cv2,numpy as np,torch,base64
 from ultralytics import YOLOE
 torch.set_num_threads(cpu);cv2.setNumThreads(cpu);start=time.monotonic();os.chdir('/cache/models');model=YOLOE('yoloe-11s-seg.pt');model.set_classes(test_config['detector_prompts']);original=json.loads(pathlib.Path(f'/cache/result-{cpu}.json').read_text());ocr={(r['source'],r['ts']):r['items'] for r in original['ocr'] if r['config']=='1920'};result={'cpu':cpu,'detector':[],'samples':{}};tiles=[]
 for source,data in videos.items():
  open('/tmp/native.mp4','wb').write(data);cap=cv2.VideoCapture('/tmp/native.mp4');step=test_config['main_step'] if source=='main' else test_config['negative_step'];duration=cap.get(cv2.CAP_PROP_FRAME_COUNT)/cap.get(cv2.CAP_PROP_FPS)
  for ts in np.arange(0,duration,step):
   cap.set(cv2.CAP_PROP_POS_MSEC,float(ts)*1000);ok,im=cap.read()
   if not ok:continue
   tic=time.monotonic();pred=model.predict(im,device='cpu',conf=test_config['detector_confidence'],imgsz=test_config['native_detector_imgsz'],verbose=False)[0];items=[{'box':box.xyxy[0].tolist(),'confidence':float(box.conf[0]),'label':model.names[int(box.cls[0])]} for box in pred.boxes];result['detector'].append({'source':source,'ts':float(ts),'mode':'full_native','seconds':time.monotonic()-tic,'items':items})
   if source=='main' and float(ts) in test_config['icon_review_times']:
    out=im.copy()
    for item in ocr.get((source,float(ts)),[]):cv2.polylines(out,[np.array(item['box']).astype(int)],True,(0,255,0),2)
    others=[i for row in original['detector'] if row['source']==source and row['ts']==ts for i in row['items']]
    for item in others+items:
     x1,y1,x2,y2=map(int,item['box']);cv2.rectangle(out,(x1,y1),(x2,y2),(0,0,255),2)
    ok,b=cv2.imencode('.jpg',out,[cv2.IMWRITE_JPEG_QUALITY,80]);result['samples']['native-'+str(float(ts))]=base64.b64encode(b).decode()
   if items:
    out=im.copy()
    for item in items:
     x1,y1,x2,y2=map(int,item['box']);cv2.rectangle(out,(x1,y1),(x2,y2),(0,0,255),3)
    tile=np.full((300,480,3),255,dtype=np.uint8);tile[30:]=cv2.resize(out,(480,270));cv2.putText(tile,f'{source} {ts:g}s',(5,22),0,.6,(0,0,0),1);tiles.append(tile)
  cap.release();print('NATIVE_SOURCE_DONE',cpu,source,round(time.monotonic()-start,1),flush=True)
 if tiles:
  sheet=np.full((((len(tiles)+3)//4)*300,1920,3),255,dtype=np.uint8)
  for n,tile in enumerate(tiles):sheet[n//4*300:n//4*300+300,n%4*480:n%4*480+480]=tile
  ok,b=cv2.imencode('.jpg',sheet,[cv2.IMWRITE_JPEG_QUALITY,85]);result['samples']['native-contact']=base64.b64encode(b).decode()
 result['elapsed_s']=time.monotonic()-start;return result
@app.function(image=base,cpu=(2,2),memory=(8192,8192),timeout=600,max_containers=1,min_containers=0,scaledown_window=2,volumes={'/cache':vol},retries=0)
def native2(v,r,t,server=False,test_config=None):return native_impl(2,v,test_config)
@app.function(image=base,cpu=(4,4),memory=(8192,8192),timeout=600,max_containers=1,min_containers=0,scaledown_window=2,volumes={'/cache':vol},retries=0)
def native4(v,r,t,server=False,test_config=None):return native_impl(4,v,test_config)

@app.function(image=base,cpu=(2,2),memory=(8192,8192),timeout=600,max_containers=1,min_containers=0,scaledown_window=2,volumes={'/cache':vol},retries=0)
def simple2(v,r,t,server=False,test_config=None):return recrop_impl(2,v,r,t,simple=True)
@app.function(image=base,cpu=(4,4),memory=(8192,8192),timeout=600,max_containers=1,min_containers=0,scaledown_window=2,volumes={'/cache':vol},retries=0)
def simple4(v,r,t,server=False,test_config=None):return recrop_impl(4,v,r,t,simple=True)

@app.local_entrypoint()
def main(stage:str='all'):
 import base64
 if stage in ['all','cache']:
  res=cache_models.remote(json.loads((HERE/'config.json').read_text()));(HERE/'cache.json').write_text(json.dumps(res,indent=2));print(res)
 if stage=='cache':return
 videos={k:pathlib.Path(p).read_bytes() for k,p in {'main':'/home/ubuntu/wevisone-modal/p0-context/context-20261106-224827/input/guangzhou-context.mp4','mall':'/home/ubuntu/wevisone-modal/videos-cn/03_mall_corridor_negative.mp4','airport':'/home/ubuntu/wevisone-modal/videos/02_airport_transport_negative.mp4'}.items()}
 for n,fn in [(2,eval2),(4,eval4)]:
  if stage not in ['all',str(n),'server'+str(n),'class'+str(n),'clip'+str(n),'board'+str(n),'native'+str(n),'simple'+str(n)]:continue
  server=stage.startswith('server')
  res=(classify2 if stage=='class2' else clip2 if stage=='clip2' else clip4 if stage=='clip4' else board2 if stage=='board2' else board4 if stage=='board4' else native2 if stage=='native2' else native4 if stage=='native4' else simple2 if stage=='simple2' else simple4 if stage=='simple4' else fn).remote(videos,json.loads((HERE/'a2.json').read_text())+(json.loads((HERE/'probes.json').read_text()) if server else []),json.loads((HERE/'taxonomy.json').read_text()),server,json.loads((HERE/'config.json').read_text()))
  for ts,data in res.pop('samples',{}).items():(HERE/f'evidence-{n}-{ts}.jpg').write_bytes(base64.b64decode(data))
  if stage.startswith('simple'):
   (HERE/f'clip-simple-result-{n}.json').write_text(json.dumps(res,ensure_ascii=False,indent=2));base_result=json.loads((HERE/f'result-{n}.json').read_text());base_result['clip_simple']=res['clip'];base_result['simple_text_setup_s']=res['text_encode_setup_s'];base_result['simple_clip_elapsed_s']=res['elapsed_s'];res=base_result
  if stage.startswith('native'):
   (HERE/f'native-result-{n}.json').write_text(json.dumps(res,ensure_ascii=False,indent=2));base_result=json.loads((HERE/f'result-{n}.json').read_text());base_result['detector']=[x for x in base_result['detector'] if x['mode']!='full_native']+res['detector'];base_result['native_elapsed_s']=res['elapsed_s'];res=base_result
  if stage.startswith('board'):
   (HERE/f'board-result-{n}.json').write_text(json.dumps(res,ensure_ascii=False,indent=2));base_result=json.loads((HERE/f'result-{n}.json').read_text());base_result['detector']=[x for x in base_result['detector'] if x['mode']!='ocr_board']+res['detector'];base_result['board_elapsed_s']=res['elapsed_s'];res=base_result
  if stage.startswith('clip'):
   (HERE/f'clip-exact-result-{n}.json').write_text(json.dumps(res,ensure_ascii=False,indent=2));base_result=json.loads((HERE/f'result-{n}.json').read_text());base_result['previous_best_view_clip']=base_result.get('clip',[]);base_result['clip']=res['clip'];base_result['exact_clip_elapsed_s']=res['elapsed_s'];res=base_result
  if stage=='class2':
   (HERE/f'class-result-{n}.json').write_text(json.dumps(res,ensure_ascii=False,indent=2));base_result=json.loads((HERE/f'result-{n}.json').read_text());base_result['classification']=res['classification'];base_result['clip']=res.get('clip',[]);base_result['descriptor']=res['descriptor'];base_result['historical_errors']=base_result['errors'];base_result['errors']=res['errors'];base_result['classification_recovery_elapsed_s']=res['elapsed_s'];res=base_result
  if server:
   (HERE/f'server-result-{n}.json').write_text(json.dumps(res,ensure_ascii=False,indent=2));base_result=json.loads((HERE/f'result-{n}.json').read_text());base_result['ocr']=[x for x in base_result['ocr'] if x['config']!='server_rec1920']+res['ocr'];base_result['detector']=[x for x in base_result['detector'] if not x.get('supplemental')]+res['detector'];base_result['versions'].update(res['versions']);base_result['source_sha256']=res.get('source_sha256');base_result['supplemental_hardware']=res.get('hardware');base_result['server_rec']=res.get('server_rec');base_result['probes']=res.get('probes',[]);base_result['descriptor']=res['descriptor'];base_result['supplemental_elapsed_s']=res['elapsed_s'];res=base_result
  (HERE/f'result-{n}.json').write_text(json.dumps(res,ensure_ascii=False,indent=2));print('finished',n,res['elapsed_s'])
