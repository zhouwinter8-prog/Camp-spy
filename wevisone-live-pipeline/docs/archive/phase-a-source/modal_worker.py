"""Bounded ephemeral inference process; stdin/stdout protocol, no public endpoint."""
import base64
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modal
MODEL_REV = '6b44a45873b4bbc7dca383922504430dc60eca23'
SOURCE_REV = '9a6bcd85404505df0d05cfb5d97512ccacf35dee'
image = None
if modal.is_local():
    from role_image import image

app = modal.App('irisview-live-inference')


@app.cls(image=image, gpu='A10G', cpu=2, memory=16384, timeout=75,
         retries=0, max_containers=1, scaledown_window=10)
class Vision:
    @modal.enter()
    def load(self):
        print('STARTUP vision_container_enter',time.time(),flush=True)
        sys.path.insert(0, '/opt/wevisone')
        from wevisone_vl import WeVisOneVL
        self.engine = WeVisOneVL('/opt/model', backend='transformers',
                                device='cuda:0', dtype='bfloat16')
        sys.path.insert(0,'/opt')
        from text_classifier import TextClassifier
        print('STARTUP vision_weights_loaded',time.time(),flush=True)
        self.classifier=TextClassifier()
        print('STARTUP text_weights_loaded',time.time(),flush=True)

    @modal.method()
    def warmup(self):
        return {'model': 'WeVisOne-VL 4B BF16', 'ready_at': time.time()}

    @modal.method()
    def understand_batch(self,jobs):
        sys.path.insert(0,'/opt')
        from understanding import infer_batch
        return infer_batch(self.engine,jobs,self.classifier)

    @modal.method()
    def gpu_batch(self,jobs,texts):
        from understanding import gpu_batch
        return gpu_batch(self.engine,jobs,texts,self.classifier)

    @modal.method()
    def classify(self,texts):return self.classifier.classify(texts)

    @modal.method()
    def classify_eval(self,texts):
        saved=self.classifier.cache;self.classifier.cache={}
        try:return self.classifier.classify(texts)
        finally:self.classifier.cache=saved

    @modal.method()
    def ground(self,jpeg,queries):
        import io
        from PIL import Image
        from wevisone_vl.visualization import parse_predictions
        im=Image.open(io.BytesIO(jpeg)).convert('RGB');start=time.time();objects=[];calls=[]
        for query in queries:
            begin=time.time()
            r=self.engine.predict(im,task='referring',query=query,max_new_tokens=96,temperature=0,decode_matting=False)
            calls.append(dict(task='referring',query=query,prompt=r.prompt,response=r.response,started_at=begin,finished_at=time.time()))
            for values in parse_predictions(r.response,*im.size).values():
                for item in values:
                    if item['type']=='box':objects.append(dict(box=item['coords'],query=query,confidence=0.,kind='object'))
        from realtime_policy import reasonable_box
        objects=[obj for obj in objects if reasonable_box(obj['box'],im.width,im.height)]
        if objects:
            from understanding import read_batch
            jobs=[]
            for i,obj in enumerate(objects):
                box=obj['box'];crop=im.crop((max(0,box[0]-12),max(0,box[1]-12),min(im.width,box[2]+12),min(im.height,box[3]+12)));buf=io.BytesIO();crop.save(buf,'JPEG')
                jobs.append(dict(track_id=str(i),kind='object',jpeg=buf.getvalue()))
            read=read_batch(self.engine,jobs);calls+=read['calls'];accepted=[]
            import re
            for obj,value in zip(objects,read['readings']):
                text=value['text']
                # Generic visible-symbol evidence, not the referring query.
                from text_classifier import TAXONOMY
                words=[word for spec in TAXONOMY.values() if obj['query'] in spec.get('queries',[]) for word in spec.get('descriptors',[])]
                if any(word in text.lower() for word in words) and text and not re.search(r'看不清|无法|没有|不是|不确定|可能|看不到',text) and re.search(r'图标|标识|标志|箭头|符号|厕所|洗手间|卫生间|出口|ATM|地铁|充电|洗手',text,re.I):
                    obj.update(confidence=.85,visual_reading=text);accepted.append(obj)
            objects=accepted
        return dict(objects=objects,calls=calls,gpu_seconds=time.time()-start)


def emit(data):
    print('PIPELINE_JSON ' + json.dumps(data, ensure_ascii=False), flush=True)


cpu_image = modal.Image.debian_slim(python_version='3.12').apt_install('libgl1','libglib2.0-0').pip_install('rapidocr_onnxruntime==1.4.4', 'onnxruntime==1.20.1', 'numpy<2', 'opencv-python-headless==4.10.0.84')

@app.cls(image=cpu_image, cpu=2, memory=2048, timeout=30, retries=0,
         max_containers=1, scaledown_window=10)
class Screen:
    @modal.enter()
    def load(self):
        print('STARTUP cpu_container_enter',time.time(),flush=True)
        from rapidocr_onnxruntime import RapidOCR
        self.engine=RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)
    @modal.method()
    def warmup(self):return {'ready':True}
    @modal.method()
    def scan_many(self,jpegs,seeds=()):
        import cv2,numpy as np
        templates=[]
        for seed in seeds:
            reference=cv2.imdecode(np.frombuffer(seed['jpeg'],dtype=np.uint8),cv2.IMREAD_GRAYSCALE);x1,y1,x2,y2=map(int,seed['box']);template=reference[max(0,y1):y2,max(0,x1):x2]
            if template.size and min(template.shape)>=5 and template.std()>8:templates.append((seed,template))
        results=[]
        for jpeg in jpegs:
            result=self.scan.local(jpeg);image=cv2.imdecode(np.frombuffer(jpeg,dtype=np.uint8),cv2.IMREAD_GRAYSCALE);objects=[]
            for seed,template in templates:
                best=None
                for scale in [.9,1.,1.1]:
                    candidate=cv2.resize(template,None,fx=scale,fy=scale)
                    if candidate.shape[0]>=image.shape[0] or candidate.shape[1]>=image.shape[1]:continue
                    scores=cv2.matchTemplate(image,candidate,cv2.TM_CCOEFF_NORMED);_,score,_,loc=cv2.minMaxLoc(scores)
                    if best is None or score>best[0]:best=(score,loc,candidate.shape)
                if best and best[0]>=.8:
                    score,(x,y),(h,w)=best;objects.append(dict(kind='object',query=seed['query'],confidence=float(score),box=[x,y,x+w,y+h],cpu_tracked=True))
            result['objects']=objects;results.append(result)
        return results

    @modal.method()
    def scan(self,jpeg):
        started=time.time()
        rows,elapsed=self.engine(jpeg)
        texts=[dict(text=r[1],confidence=float(r[2]),box=[float(min(p[0] for p in r[0])),float(min(p[1] for p in r[0])),float(max(p[0] for p in r[0])),float(max(p[1] for p in r[0]))]) for r in rows or []]
        # Generic mirror clue: only uncertain text, bounded recognition-only checks.
        # A clue is retained as evidence, never used as a readable world sign.
        candidates=sorted([r for r in texts if r['confidence']<.82 and len(r['text'])>=2],key=lambda r:r['confidence'])[:2]
        if candidates:
            import cv2,numpy as np
            im=cv2.imdecode(np.frombuffer(jpeg,dtype=np.uint8),cv2.IMREAD_COLOR)
            for row in candidates:
                x1,y1,x2,y2=map(int,row['box']);crop=im[max(0,y1):max(0,y2),max(0,x1):max(0,x2)]
                if not crop.size:continue
                result,_=self.engine(cv2.flip(crop,1),use_det=False,use_cls=False)
                if result and isinstance(result[0][0],str):
                    text,confidence=result[0][0],float(result[0][1]);row['mirror_check']=dict(text=text,confidence=confidence)
                    row['reflection']=confidence>=.9 and confidence-row['confidence']>=.18
        return dict(started_at=started,finished_at=time.time(),elapsed=elapsed,texts=texts)

if __name__ == '__main__':
    import os,signal
    from concurrent.futures import ThreadPoolExecutor
    signal.signal(signal.SIGALRM,lambda *_:(_ for _ in ()).throw(TimeoutError('295s worker wall')))
    signal.alarm(295);os.chdir(Path(__file__).resolve().parents[1])
    emit({'startup':True,'stage':'app_initializing','at':time.time()})
    with app.run():
        if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps({'app_id':app.app_id,'started_at':time.time()}))
        engine=Vision();screen=Screen()
        with ThreadPoolExecutor(max_workers=2) as pool:
            from concurrent.futures import as_completed
            pending={}
            for name,method in [('vision',engine.warmup.remote),('cpu',screen.warmup.remote)]:
                emit({'startup':True,'stage':name+'_requested','at':time.time()})
                pending[pool.submit(method)]=name
            for future in as_completed(pending):
                name=pending[future]
                try:result=future.result()
                except Exception as exc:
                    emit({'error':name+' warmup: '+type(exc).__name__+': '+str(exc),'stage':name+'_failed'});raise
                emit({'startup':True,'stage':name+'_ready','at':time.time(),'result':result})
            emit({'ready':True,'ready_at':time.time()})
            def execute(req):
                try:
                    op=req['op']
                    if op=='scan_many':result=screen.scan_many.remote([base64.b64decode(j) for j in req['jpegs']],[dict(s,jpeg=base64.b64decode(s['jpeg'])) for s in req.get('seeds',[])])
                    elif op=='understand_batch':
                        jobs=[dict(j,jpeg=base64.b64decode(j['jpeg'])) for j in req['jobs']];result=engine.understand_batch.remote(jobs)
                    elif op=='gpu_batch':
                        jobs=[dict(j,jpeg=base64.b64decode(j['jpeg'])) for j in req['jobs']];result=engine.gpu_batch.remote(jobs,req['texts'])
                    elif op=='classify':result=engine.classify.remote(req['texts'])
                    elif op=='classify_eval':result=engine.classify_eval.remote(req['texts'])
                    elif op=='ground':result=engine.ground.remote(base64.b64decode(req['jpeg']),req['queries'])
                    else:raise ValueError('unknown operation')
                    emit({'id':req['id'],'result':result})
                except Exception as exc:emit({'id':req['id'],'error':str(exc)})
            for line in sys.stdin:pool.submit(execute,json.loads(line))
    signal.alarm(0)
