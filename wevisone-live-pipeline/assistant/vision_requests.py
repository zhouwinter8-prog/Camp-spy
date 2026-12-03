"""Explicit, latest-only VLM requests. No robot actions or personal-memory writes."""
import base64
import copy
import io
import json
import math
import os
import threading
import time
import uuid
import urllib.request
from PIL import Image


class OpenAICompatibleVision:
    def __init__(self):
        self.url = os.environ.get('SHANYOU_VLM_URL', '')
        self.key = os.environ.get('SHANYOU_VLM_API_KEY', '')
        self.model = os.environ.get('SHANYOU_VLM_MODEL', '')

    def __call__(self, job, timeout):
        if not self.url or not self.model:
            raise ValueError('vision-not-configured')
        prompt = ('仅描述图像中可见内容，不推断人体健康或执行设备动作。'
                  '返回JSON对象：status为ok或unknown，description为中文描述，'
                  'candidate_id为候选编号或null，needs_confirmation为布尔值。'
                  'select_person任务只能从给出的候选中选择，无法确定则unknown。')
        payload = dict(model=self.model, max_tokens=350, messages=[
            dict(role='system', content=prompt),
            dict(role='user', content=[
                dict(type='text', text=json.dumps(dict(task=job['task_type'], question=job['question'], candidates=job['candidates']), ensure_ascii=False)),
                dict(type='image_url', image_url=dict(url='data:image/jpeg;base64,'+base64.b64encode(job['jpeg']).decode()))])])
        headers = {'Content-Type':'application/json'}
        if self.key: headers['Authorization'] = 'Bearer '+self.key
        req = urllib.request.Request(self.url, json.dumps(payload).encode(), headers)
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read(262145)
        if len(raw)>262144: raise ValueError('response-too-large')
        return json.loads(raw)['choices'][0]['message']['content']


def validate_result(raw, job):
    if isinstance(raw, str):
        raw = raw.strip()
        if raw.startswith('```') and raw.endswith('```'):
            raw = raw.split('\n',1)[1].rsplit('```',1)[0]
        raw = json.loads(raw)
    if not isinstance(raw, dict): raise ValueError('invalid-result')
    status, description = raw.get('status'), raw.get('description')
    candidate, confirmation = raw.get('candidate_id'), raw.get('needs_confirmation')
    if status not in ('ok','unknown') or not isinstance(description,str) or not 0<len(description)<=1500 or type(confirmation) is not bool:
        raise ValueError('invalid-result')
    ids = [c['id'] for c in job['candidates']]
    if candidate is not None and (not isinstance(candidate,str) or candidate not in ids): raise ValueError('invalid-candidate')
    if job['task_type']=='select_person' and status=='ok' and candidate is None: raise ValueError('missing-candidate')
    return dict(status=status, description=description, candidate_id=candidate,
                needs_confirmation=confirmation or job['task_type']=='select_person')


class VisionRequests:
    def __init__(self, provider=None, timeout=12, max_age=20, context=lambda:None):
        self.provider = provider or OpenAICompatibleVision()
        self.timeout, self.max_age, self.context = timeout, max_age, context
        self.cv = threading.Condition()
        self.revision = 0
        self.pending = None
        self.closed = False
        self.state = dict(status='idle', revision=0)
        self.events = []
        threading.Thread(target=self._work, daemon=True).start()

    def _log(self, job, outcome, **extra):
        # Metadata only: no image, prompt, description, provider error or credential.
        self.events.append(dict(request_id=job['request_id'], frame_id=job['frame_id'],
                                task_type=job['task_type'], outcome=outcome, at=time.time(), **extra))
        self.events = self.events[-100:]

    def submit(self, data):
        task = data.get('task_type','describe_scene')
        question = data.get('question','请简短描述当前画面。')
        candidates = data.get('candidates',[])
        if task not in ('describe_scene','select_person') or not isinstance(question,str) or len(question)>500: raise ValueError('invalid-task')
        if not isinstance(candidates,list) or len(candidates)>20: raise ValueError('invalid-candidates')
        for c in candidates:
            if not isinstance(c,dict) or not isinstance(c.get('id'),str) or not 0<len(c['id'])<=80 or not isinstance(c.get('box'),list) or len(c['box'])!=4 or any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1 for x in c['box']): raise ValueError('invalid-candidates')
        if any(c['box'][0]>=c['box'][2] or c['box'][1]>=c['box'][3] for c in candidates): raise ValueError('invalid-candidates')
        if len({c['id'] for c in candidates})!=len(candidates) or (task=='select_person' and not candidates): raise ValueError('invalid-candidates')
        captured = data['captured_at']
        if type(captured) not in (int,float) or not math.isfinite(captured) or not 0<=time.time()-captured<=self.max_age: raise ValueError('stale-frame')
        frame_id = data['frame_id']
        if type(frame_id) is not int or frame_id<0: raise ValueError('invalid-frame')
        encoded = data['image_base64']
        if not isinstance(encoded,str) or len(encoded)>1800000: raise ValueError('image-too-large')
        image = Image.open(io.BytesIO(base64.b64decode(encoded,validate=True)))
        if image.width*image.height>12000000: raise ValueError('image-too-large')
        image = image.convert('RGB'); image.thumbnail((960,960))
        output=io.BytesIO(); image.save(output,'JPEG',quality=80)
        with self.cv:
            if self.closed: raise ValueError('vision-closed')
            self.revision+=1
            if self.pending: self._log(self.pending,'superseded-before-start')
            job=dict(request_id=uuid.uuid4().hex, task_revision=self.revision, frame_id=frame_id,
                     captured_at=captured, submitted_at=time.time(), task_type=task, question=question,
                     candidates=copy.deepcopy(candidates), jpeg=output.getvalue(), context=self.context())
            self.pending=job
            self.state=dict(status='queued',request_id=job['request_id'],revision=self.revision)
            self.cv.notify()
            return dict(self.state)

    def cancel(self):
        with self.cv:
            self.revision+=1
            if self.pending: self._log(self.pending,'cancelled-before-start')
            self.pending=None
            self.state=dict(status='cancelled',revision=self.revision)
            return dict(self.state)

    def snapshot(self):
        with self.cv:
            if self.state.get('status')=='running' and time.time()>self.state.get('deadline',float('inf')):
                self.state['status']='timeout'
            if self.state.get('status')=='done' and (time.time()-self.state['captured_at']>self.max_age or self.state['_context']!=self.context()):
                self.state=dict(status='expired',revision=self.revision)
            return copy.deepcopy({k:v for k,v in self.state.items() if not k.startswith('_')})

    def close(self):
        self.cancel()
        with self.cv:
            self.closed=True; self.cv.notify()

    def _work(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.closed or self.pending is not None)
                if self.closed: return
                job=self.pending; self.pending=None
                if job['context']!=self.context() or time.time()-job['captured_at']>self.max_age:
                    self.state=dict(status='expired',revision=self.revision); self._log(job,'expired-before-start'); continue
                self.state.update(status='running',deadline=time.time()+self.timeout)
            started=time.time()
            try:
                result=validate_result(self.provider(job,self.timeout),job)
                outcome='done'
            except Exception:
                result=None; outcome='error'
            elapsed=time.time()-started
            if elapsed>=self.timeout: outcome='timeout'; result=None
            with self.cv:
                if self.closed or job['task_revision']!=self.revision or job['context']!=self.context():
                    outcome='superseded'; result=None
                elif time.time()-job['captured_at']>self.max_age:
                    outcome='expired'; result=None
                if job['task_revision']==self.revision:
                    self.state=dict(status=outcome,revision=self.revision,request_id=job['request_id'],
                                    captured_at=job['captured_at'],_context=job['context'])
                    if result: self.state['result']=result
                self._log(job,outcome,image_bytes=len(job['jpeg']),queue_ms=round((started-job['submitted_at'])*1000),model_ms=round(elapsed*1000))
