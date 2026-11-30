import json,re,statistics,hashlib
from pathlib import Path
H=Path(__file__).resolve().parent; R=H.parents[1]
m=json.loads((H/'manifest.json').read_text())
rows=[json.loads(l) for p in (H/'raw').glob('*/*.jsonl') for l in p.read_text().splitlines() if l.strip()]
def obj(s):
 try:return json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',s.strip()))
 except Exception:
  for pat in [r'\{[\s\S]*\}',r'\[[\s\S]*\]']:
   z=re.search(pat,s)
   if z:
    try:return json.loads(z[0])
    except Exception:pass
 return None
def norm(s):return re.sub(r'\s+','',str(s)).replace('未知','不确定').translate(str.maketrans('馬業樂','马业乐'))
def lev(a,b):
 v=list(range(len(b)+1))
 for i,x in enumerate(a):
  w=[i+1]
  for j,y in enumerate(b):w.append(min(w[-1]+1,v[j+1]+1,v[j]+(x!=y)))
  v=w
 return v[-1]
def textocr(s):
 refs=re.findall(r'<ref>(.*?)</ref>',s,re.S)
 if refs:return ''.join(refs)
 content=re.findall(r'"text_content"\s*:\s*"([^"]*)"',s)
 if content:return ''.join(content)
 o=obj(s)
 if isinstance(o,list):return ''.join(str(x.get('text_content',x.get('text',x.get('label','')))) if isinstance(x,dict) else str(x) for x in o)
 return re.sub(r'<[^>]*>|\[[\d\s,.]+\]','',s)
def boxes(s):
 out=[]
 for q in re.findall(r'<box>(.*?)</box>',s,re.S):
  nums=re.findall(r'-?\d+(?:\.\d+)?',q)
  if nums and len(nums)%4==0:
   out.extend([list(map(float,nums[i:i+4])) for i in range(0,len(nums),4)])
 o=obj(s)
 def walk(x):
  if isinstance(x,dict):
   for k,v in x.items():
    if k in ['bbox','box','bbox_format','bbox_2d'] and isinstance(v,list) and len(v)==4 and all(isinstance(a,(int,float)) for a in v):out.append(v)
    else:walk(v)
  elif isinstance(x,list):
   if len(x)==4 and all(isinstance(a,(int,float)) for a in x):out.append(x)
   else:
    for v in x:walk(v)
 walk(o);return out
def hit(b,t):
 b=[b[0]*.96,b[1]*.54,b[2]*.96,b[3]*.54]
 return t[0]<=(b[0]+b[2])/2<=t[2] and t[1]<=(b[1]+b[3])/2<=t[3]
def yes(s):
 s=re.sub(r'^[\s"`]+','',s)
 if s.startswith(('没有','无','否')):return 'no'
 if s.startswith(('看不清','不确定')):return 'unclear'
 if s.startswith('有') and not s.startswith('有没有'):return 'yes'
 return 'invalid'
lookup={(r['model'],r['id']):r for r in rows}
lines=['# 离线模型对比（草稿真值）','', '本报告只记录测量，不作最终选型。分类与视觉真值仍待 Claude 复核。每次调用 batch=1、temperature=0；同步墙钟耗时包含预处理、生成和解码，不等同于 GPU 忙碌时间。','', '## A 图标', '', '|模型|整帧正例中心命中|反例返回框|裁图正例答有|裁图反例答有|裁图协议无效|','|---|---:|---:|---:|---:|---:|']
scored=[]
for model in ['wevisone','vl']:
 a=[]
 for c in m['A']:
  r=lookup.get((model,c['id']+'-full'));q=lookup.get((model,c['id']+'-crop'))
  if not r or not q:continue
  bs=boxes(r['raw']);a.append(dict(id=c['id'],positive=c['positive'],localization=any(hit(b,c['target_box_960']) for b in bs) if c['positive'] else bool(bs),answer=yes(q['raw']),raw_full=r['raw'],raw_crop=q['raw']))
 scored.append(dict(section='A',model=model,cases=a))
 lines.append(f"|{model}|{sum(x['localization'] for x in a if x['positive'])}/{sum(x['positive'] for x in a)}|{sum(x['localization'] for x in a if not x['positive'])}|{sum(x['answer']=='yes' for x in a if x['positive'])}|{sum(x['answer']=='yes' for x in a if not x['positive'])}|{sum(x['answer']=='invalid' for x in a)}|")
lines+=['','定位按输出0–1000坐标转换到960×540，预测框中心落在标注图标内才算命中；无可解析框不算命中，也不等于明确回答没有。所有原文见 scored.json。','', '## B 招牌读字','','|样本|参考|WeVisOne|Qwen VL|','|---|---|---|---|']
for c in m['B_crop']:
 vals=[]
 for model in ['wevisone','vl']:
  r=lookup.get((model,c['id'])); raw=r['raw'] if r else '未完成';got=textocr(raw)
  pattern=r'[A-Za-z]' if 'LEGO' in c['reference_transcript'].upper() else r'[\u4e00-\u9fff]'
  ref=''.join(re.findall(pattern,norm(c['reference_transcript']))).lower();hyp=''.join(re.findall(pattern,norm(got))).lower()
  scored.append(dict(section='B_crop',model=model,id=c['id'],raw=raw,reference=ref,hypothesis=hyp,errors=lev(ref,hyp),characters=len(ref)))
  vals.append(got.replace('|','/').replace('\n',' ')[:300])
 lines.append('|'+ '|'.join([c['id'],c['reference_transcript']]+vals)+'|')
for model in ['wevisone','vl']:
 x=[s for s in scored if s['section']=='B_crop' and s['model']==model];lines+=['',f"{model} CER：{sum(z['errors'] for z in x)}/{sum(z['characters'] for z in x)}。开发集仅中文字符，LEGO仅拉丁字符；不代表所有文字脚本的完整CER。"]
lines+=['','### 整帧店名','','|帧|参考店名|模型|原始回答|漏掉参考数|未匹配名称数（待人工核验）|','|---|---|---|---|---:|---:|']
for c in m['B_full']:
 for model in ['wevisone','vl']:
  r=lookup.get((model,c['id']));s=r['raw'] if r else '未完成';o=obj(s);names=o if isinstance(o,list) else [];expected=[x['name'] for x in c['expected_shops']];miss=sum(not any(norm(t)==norm(n) for n in names) for t in expected);un=sum(not any(norm(t)==norm(n) for t in expected) for n in names)
  lines.append(f"|{c['id']}|{'、'.join(expected)}|{model}|{s.replace(chr(10),' ').replace('|','/')}|{miss}|{un}|")
lines+=['','未匹配名称不能直接当作编造：现有真值可能漏标，须对原帧逐项核验。','', '## C 纯文本分类','','|文字|草稿类别|歧义|原分类器|简化 LM|简化 VL|','|---|---|---|---|---|---|']
for c in m['C']:
 vals=[]
 for model,suffix in [('lm','original'),('lm','simple'),('vl','simple')]:
  r=lookup.get((model,c['id']+'-'+suffix));raw=r['raw'] if r else '未完成';o=obj(raw);pred=o.get('category','') if isinstance(o,dict) else raw.strip();ok=norm(pred)==norm(c['expected_category']);scored.append(dict(section='C_'+suffix,model=model,id=c['id'],correct=ok,ambiguous=c['ambiguous'],raw=raw));vals.append(pred.replace('|','/').replace('\n',' '))
 lines.append('|'+ '|'.join([c['text'],c['expected_category'],str(c['ambiguous'])]+vals)+'|')
for model,sec in [('lm','C_original'),('lm','C_simple'),('vl','C_simple')]:
 x=[z for z in scored if z['model']==model and z['section']==sec];y=[z for z in x if not z['ambiguous']];lines+=['',f"{model}/{sec}：全量 {sum(z['correct'] for z in x)}/{len(x)}；非歧义 {sum(z['correct'] for z in y)}/{len(y)}。"]
lines+=['','## D 指令理解','','动作按冻结期望严格匹配（字段及列表顺序）；另列原文供语义复核。合法JSON不代表动作正确。','','|案例|模型|JSON对象|动作严格通过|确认通过|短回复|原文|','|---|---|---|---|---|---|---|']
for c in m['D']:
 for model in ['wevisone','lm','vl']:
  r=lookup.get((model,c['id']));raw=r['raw'] if r else '未完成';o=obj(raw);valid=isinstance(o,dict);acts=o.get('actions') if valid else None;ok=acts==c['expected_actions'] or (bool(c.get('allowed_alternative_actions')) and acts in c['allowed_alternative_actions']);confirm=valid and o.get('needs_confirm')==c['expected_needs_confirm'];short=valid and isinstance(o.get('reply'),str) and len(o['reply'])<=16
  scored.append(dict(section='D',model=model,id=c['id'],json=valid,action=bool(ok),confirm=confirm,short_reply=short,tags=c['tags'],raw=raw,expected=c['expected_actions']))
  lines.append(f"|{c['id']} {c['name']}|{model}|{valid}|{bool(ok)}|{confirm}|{short}|{raw.replace(chr(10),' ').replace('|','/')}|")
for model in ['wevisone','lm','vl']:
 x=[z for z in scored if z['section']=='D' and z['model']==model];lines+=['',f"{model}：JSON {sum(z['json'] for z in x)}/{len(x)}，动作严格 {sum(z['action'] for z in x)}/{len(x)}，确认 {sum(z['confirm'] for z in x)}/{len(x)}，短回复 {sum(z['short_reply'] for z in x)}/{len(x)}。"]
 for tag in ['context','correction','clarify','confirm']:
  y=[z for z in x if tag in z['tags']];lines.append(f"- {tag}：{sum(z['action'] and z['confirm'] for z in y)}/{len(y)}")
lines+=['','## E 时间与资源','','|模型/调用|次数|中位秒|最大秒|峰值allocated GiB|','|---|---:|---:|---:|---:|']
for model in ['wevisone','lm','vl']:
 for sec in ['A1','A2','B_crop','B_full','C_original','C_simple','D']:
  x=[z for z in rows if z['model']==model and z['section']==sec]
  if x:lines.append(f"|{model}/{sec}|{len(x)}|{statistics.median(z['wall_s'] for z in x):.3f}|{max(z['wall_s'] for z in x):.3f}|{max(z['memory']['peak_allocated_bytes'] for z in x)/2**30:.2f}|")
for p in (H/'raw').glob('*/load.json'):lines+=['',f"加载记录 {p.relative_to(H)}：",'```json',p.read_text(),'```']
lines+=['','## 输入、提示词与环境','','测试清单 manifest.json 在推理前冻结；原始响应与完整 chat template 在 raw/*/*.jsonl。A/B输入与提问完全一致。WeVisOne使用官方 referring/ocr/freeform 模板，Qwen使用官方 chat template。D 两个视觉模型都用32×32白图，文字模型不带图。C为纯文字。模型分别驻留，未测双模型同时驻留表现。','', 'Qwen VL 使用独立派生镜像 transformers 4.57.3；WeVisOne 基线镜像不修改。权重只放云端Volume，固定版本见 model-revisions.json；torch/transformers实际版本见加载记录。','', '```json',json.dumps(m['prompts'],ensure_ascii=False,indent=2),'```','', 'D固定动作提示：','```',m['D_schema_prompt'],'```','', 'C简化提示：从以下类别中选一个最合适的类别：{类别名列表}。看不清或无法确定选不确定。只输出JSON：{"category":"类别名"}。待分类文字：{JSON文字}。原分类器完整随机菜单随每条结果保存。']
(H/'scored.json').write_text(json.dumps(scored,ensure_ascii=False,indent=2));(H/'REPORT.md').write_text('\n'.join(lines)+'\n')

base=json.loads((R/'runtime/unify-a2/live/gpu-service.json').read_text());calls=[c for b in base for c in b.get('calls',[])];nv=sum(c.get('batch_size',1) for c in calls if c['task']=='visual_transcription');nc=sum(c.get('batch_size',1) for c in calls if c['task']=='text_classification');v=[r['wall_s'] for r in rows if r['model']=='vl' and r['section']=='B_crop'];t=[r['wall_s'] for r in rows if r['model']=='vl' and r['section']=='C_simple']
if v and t:
 estimate=nv*statistics.median(v)+nc*statistics.median(t)
 with (H/'REPORT.md').open('a') as f:f.write(f"\n40秒原视频按A2实际图像槽数 {nv}、文字分类槽数 {nc}，用本次VL单样本中位耗时换算约 {estimate:.2f} 秒。未含用户新指令、定位恢复、加载、网络排队，未假设批处理加速；这是离线墙钟服务需求估算，不是实时验收。\n")
def semantic(actions,expected):
 if actions==[] and expected==[{'action':'none'}]:return True
 if not isinstance(actions,list) or len(actions)!=len(expected):return False
 for a,e in zip(actions,expected):
  if not isinstance(a,dict) or a.get('action')!=e['action']:return False
  for k,v in e.items():
   if k=='action':continue
   got=a.get(k)
   if k=='old_target' and got is None:got=a.get('target')
   if k=='target' and isinstance(got,str):got=re.sub(r'^找','',got)
   aliases={'餐厅':['餐厅','吃饭的地方','餐馆'],'全部':['全部','所有','全部记忆','所有记忆']}
   if k=='options':
    if not isinstance(got,list) or len(got)<2:return False
    if not all(any(norm(t)==norm(n) for n in got) for t in v):return False
   elif v in aliases:
    if got not in aliases[v]:return False
   elif norm(got)!=norm(v):return False
 return True
with (H/'REPORT.md').open('a') as f:
 f.write('\n### D 语义复核\n\n忽略动作无关的冗余字段，餐厅与“吃饭的地方”视为同义，target去掉前缀“找”，replace_task的target可表达old_target，空动作等价none；仍要求动作、对象及必要模式正确。澄清选项要求覆盖冻结选项。此规则与严格字段匹配并列报告。\n\n|模型|语义动作通过|动作及确认同时通过|\n|---|---:|---:|\n')
 for model in ['wevisone','lm','vl']:
  results=[]
  for c in m['D']:
   r=lookup.get((model,c['id']));o=obj(r['raw']) if r else None
   ok=isinstance(o,dict) and any(semantic(o.get('actions'),e) for e in [c['expected_actions']]+c.get('allowed_alternative_actions',[]));results.append(dict(id=c['id'],ok=ok,confirm=isinstance(o,dict) and o.get('needs_confirm')==c['expected_needs_confirm']))
  f.write(f"|{model}|{sum(x['ok'] for x in results)}/{len(results)}|{sum(x['ok'] and x['confirm'] for x in results)}/{len(results)}|\n")
  (H/(model+'-D-semantic.json')).write_text(json.dumps(results,indent=2))

with (H/'REPORT.md').open('a') as f:
 f.write('\n### A 方向与格式补充\n\n|模型|正例方向匹配|明确否定的反例定位回答|\n|---|---:|---:|\n')
 for model in ['wevisone','vl']:
  correct=0;neg=0
  for c in m['A']:
   r=lookup.get((model,c['id']+'-crop'));q=lookup.get((model,c['id']+'-full'))
   if c['positive'] and r and any(w in r['raw'] for w in ['直行','向上','朝上','↑']):correct+=1
   if not c['positive'] and q and re.search(r'没有|不存在|none|not.*(?:sign|restroom)|no ',q['raw'],re.I):neg+=1
  f.write(f'|{model}|{correct}/4|{neg}/10|\n')
 f.write('\n方向真值为草稿“直行”，视觉向上箭头计入直行；回答右侧/向下不匹配。A2严格按开头有/没有/看不清解析，WeVisOne输出ref/point因此记协议无效；这不等于没有检测。\n')
