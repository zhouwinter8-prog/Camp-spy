"""Final product parsers against frozen real Modal output, no new inference."""
import json,io
from pathlib import Path
from PIL import Image
from assistant.understanding.grounding import locate,ground
from assistant.understanding.vision import read_batch
from assistant.understanding.qwen import reading
H=Path(__file__).parent;OLD=H.resolve().parents[2]/'live-pipeline';rows=json.loads((H/'offline.json').read_text());lookup={r['id']:r for r in rows};m=json.loads((OLD/'eval/model_compare/manifest.json').read_text())
class Frozen:
 def __init__(self,row):self.row=row
 def generate(self,*args,**kwargs):return self.row['result']
 def image_call(self,*args,**kwargs):return self.row['result']
out=[]
for case in m['A']:
 r=lookup[case['id']+'-full'];im=Image.open(OLD/case['full']['image']).convert('RGB');boxes,_=locate(Frozen(r),im,'restroom sign');box960=[[v*(960/im.width if k%2==0 else 540/im.height) for k,v in enumerate(b)] for b in boxes]
 t=case.get('target_box_960');hit=any(t[0]<=(b[0]+b[2])/2<=t[2] and t[1]<=(b[1]+b[3])/2<=t[3] for b in box960) if t else bool(boxes)
 crop=lookup[case['id']+'-crop'];result=ground(Frozen(crop),(OLD/case['crop']['image']).read_bytes(),['restroom sign'],[dict(box=[0,0,960,540])]);out.append(dict(id=case['id'],positive=case['positive'],boxes=box960,hit=hit,accepted=bool(result['objects'])))
b=[]
for case in m['B_crop']:
 row=lookup[case['id']];r=read_batch(Frozen(row),[dict(track_id=case['id'],jpeg=(OLD/case['asset']['image']).read_bytes())]);b.append(dict(id=case['id'],reading=r['readings'][0]))
result=dict(kind='Final product parser replay of frozen real Modal responses; not a second model test',A_full_hits=sum(x['hit'] for x in out if x['positive']),A_negative_boxes=sum(bool(x['boxes']) for x in out if not x['positive']),A_crop_positive=sum(x['accepted'] for x in out if x['positive']),A_crop_negative=sum(x['accepted'] for x in out if not x['positive']),A=out,B=b)
(H/'product-parser-replay.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print({k:v for k,v in result.items() if k not in ['A','B']})
