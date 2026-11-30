"""Highest-priority jobs consumed by the existing sole GPU verifier thread."""
import queue,threading
from assistant.config import CONFIG
class DialogueQueue:
 def __init__(self):self.pending=queue.Queue()
 def submit(self,payload):
  job=dict(payload=payload,event=threading.Event(),cancelled=False);self.pending.put(job)
  if not job['event'].wait(CONFIG['agent']['timeout_s']):
   job['cancelled']=True;raise TimeoutError('dialogue queue/model timed out')
  if 'error' in job:raise RuntimeError(job['error'])
  return job['result']
 def dispatch(self,backend,on_result=None,current_request=None):
  try:job=self.pending.get_nowait()
  except queue.Empty:return False
  if job['cancelled'] or (current_request is not None and job['payload'].get('request_id') != current_request):
   job['error']='request superseded';job['event'].set();return True
  try:
   job['result']=backend.dialogue(job['payload'])
   if on_result:on_result(job['result'])
  except Exception as exc:job['error']=str(exc)
  finally:job['event'].set()
  return True
