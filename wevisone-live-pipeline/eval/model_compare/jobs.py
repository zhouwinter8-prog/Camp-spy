import io,json
from pathlib import Path
from PIL import Image
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def make_jobs(kind):
 m=json.loads((HERE/'manifest.json').read_text());jobs=[]
 def image_job(id,section,asset,prompt,task='freeform',max_new_tokens=96,**extra):
  jobs.append(dict(id=id,section=section,prompt=prompt,task=task,jpeg=(ROOT/asset['image']).read_bytes(),max_new_tokens=max_new_tokens,**extra))
 if kind in ['wevisone','vl']:
  for case in m['A']:
   image_job(case['id']+'-full','A1',case['full'],m['prompts']['A1'],task='referring',query=m['prompts']['A1'].split('description: ',1)[1].rstrip('.'))
   image_job(case['id']+'-crop','A2',case['crop'],m['prompts']['A2'],max_new_tokens=64)
  for case in m['B_crop']:image_job(case['id'],'B_crop',case['asset'],m['prompts']['B_crop'],task='ocr')
  for case in m['B_full']:image_job(case['id'],'B_full',case['asset'],m['prompts']['B_full'],max_new_tokens=192)
 if kind in ['lm','vl']:
  labels=[x for x in m['taxonomy'] if x!='未知']+['不确定']
  for c in m['C']:
   prompt='从以下类别中选一个最合适的类别：'+ '、'.join(labels)+'。看不清或无法确定选不确定。只输出JSON：{"category":"类别名"}。待分类文字：'+json.dumps(c['text'],ensure_ascii=False)
   if kind=='lm':jobs.append(dict(id=c['id']+'-original',section='C_original',text=c['text'],prompt='CURRENT text_classifier.py, original random-menu definitions prompt; exact rendered prompt saved in result',original_classifier=True,max_new_tokens=12))
   jobs.append(dict(id=c['id']+'-simple',section='C_simple',prompt=prompt,max_new_tokens=32))
 blank=io.BytesIO();Image.new('RGB',(32,32),'white').save(blank,'JPEG')
 for d in m['D']:
  prompt=m['D_schema_prompt']+'\n上下文：'+json.dumps(d['context'],ensure_ascii=False)
  job=dict(id=d['id'],section='D',prompt=prompt,max_new_tokens=256)
  if kind in ['wevisone','vl']:job['jpeg']=blank.getvalue()
  jobs.append(job)
 return jobs
