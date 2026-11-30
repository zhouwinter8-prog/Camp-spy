import json,pathlib,re,statistics,collections
P=pathlib.Path(__file__).parent
cfg=json.loads((P/'config.json').read_text());truth=json.loads((P/'truth.json').read_text());a2=json.loads((P/'a2.json').read_text())
def norm(s):return re.sub(r'[^\w\u4e00-\u9fff]','',s).lower()
def distance(a,b):
 prev=list(range(len(b)+1))
 for i,x in enumerate(a,1):
  row=[i]
  for j,y in enumerate(b,1):row.append(min(row[-1]+1,prev[j]+1,prev[j-1]+(x!=y)))
  prev=row
 return prev[-1]
def matches(text,name):
 text=norm(text);name=norm(name)
 return any(distance(text[i:i+n],name)<=1 for n in [len(name)-1,len(name),len(name)+1] for i in range(max(0,len(text)-n+1)))
def candidates(items):
 out=[x['text'] for x in items]
 boxes=[]
 for i in items:
  p=i['box'];boxes.append((min(v[0] for v in p),min(v[1] for v in p),max(v[0] for v in p),max(v[1] for v in p)))
 for n,a in enumerate(items):
  x1,y1,x2,y2=boxes[n];w=x2-x1;h=y2-y1
  for m,b in enumerate(items):
   if n==m:continue
   u1,v1,u2,v2=boxes[m];bw=u2-u1;bh=v2-v1
   horizontal=(u1+u2-x1-x2)/2>.5*min(w,bw) and abs((v1+v2-y1-y2)/2)<=.6*max(h,bh) and -.3*min(w,bw)<=u1-x2<=2*max(h,bh)
   vertical=(v1+v2-y1-y2)/2>.5*min(h,bh) and abs((u1+u2-x1-x2)/2)<=.6*max(w,bw) and -.5*min(h,bh)<=v1-y2<=1.5*max(h,bh)
   if horizontal or vertical:out.append(a['text']+b['text'])
 return out
def fmt_time(xs):return f'{statistics.median(xs):.3f}/{max(xs):.3f}' if xs else '未测'
def box_iou(a,b):
 x=max(0,min(a[2],b[2])-max(a[0],b[0]));y=max(0,min(a[3],b[3])-max(a[1],b[1]));inter=x*y;return inter/max(1,(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-inter)
lines=['| 目标 | 配置 / CPU核 | 窗内命中/应测帧 | 首次命中(s) | 反例误报帧/窗外报警帧 | 耗时中位/最大(s) |','|---|---|---:|---:|---:|---:|']
details=[];summary=[]
for f in sorted(P.glob('result-*.json')):
 r=json.loads(f.read_text());cpu=r['cpu'];summary.append({'cpu':cpu,'elapsed':r['elapsed_s'],'errors':r['errors']})
 for target in cfg['targets'][:2]:
  lo,hi=target['window'];denom=round((hi-lo)*2)
  for conf in ['960','1920','tiles2x2','tiles3x2','server_rec1920']:
   rows=[x for x in r['ocr'] if x['config']==conf];main=[x for x in rows if x['source']=='main'];hit=[x for x in rows if any(matches(text,target['name']) for text in candidates(x['items']))];within=[x for x in hit if x['source']=='main' and lo<=x['ts']<hi];negative=[x for x in hit if x['source']!='main'];outside=[x for x in hit if x['source']=='main' and not lo<=x['ts']<hi];tested=sum(lo<=x['ts']<hi for x in main)
   coverage=f'{len(within)}/{tested}' if tested==denom else f'{len(within)}/{tested}（应测{denom}）' if tested else f'未测（应测{denom}）'
   negative_display=str(len(negative)) if any(x['source']!='main' for x in rows) else '未测'
   lines.append(f"| {target['name']}（OCR） | {conf}/{cpu}核 | {coverage} | {min([x['ts'] for x in within],default='—')} | {negative_display}/{len(outside)} | {fmt_time([x['seconds'] for x in main])} |")
   details.append({'cpu':cpu,'target':target['name'],'config':conf,'within_hits':len(within),'window_total':denom,'tested_window':tested,'negative_tested':sum(x['source']!='main' for x in rows),'negative_false_positive_frames':len(negative),'outside_alerts':len(outside),'single_box_window_hits':sum(any(matches(i['text'],target['name']) for i in x['items']) and lo<=x['ts']<hi and x['source']=='main' for x in rows),'raw_hits':[{'source':x['source'],'ts':x['ts'],'texts':[text for text in candidates(x['items']) if matches(text,target['name'])]} for x in hit]})
 obj=next(o for o in truth['objects'] if o['id']=='restroom');gt={x['source_ts']:[v*2 for v in x['box']] for x in obj['frames']}
 if (P/'manual_review.json').exists():gt.update({float(k):v for k,v in json.loads((P/'manual_review.json').read_text())['restroom_boxes_1920'].items()})
 for mode in ['full','ocr_proposal','ocr_board','full_native']:
  rows=[x for x in r['detector'] if x['mode']==mode];group=collections.defaultdict(list)
  for x in rows:group[(x['source'],x['ts'])].append(x)
  true=[];false=[];outside=[];coarse=[]
  for (source,ts),xs in group.items():
   items=[i for x in xs for i in x['items']];valid=[i for i in items if source=='main' and ts in gt and box_iou(i['box'],gt[ts])>=.1]
   if 26.5<=ts<29.5 and source=='main' and valid:true.append(ts)
   if source=='main' and 26.5<=ts<29.5 and ts in gt and any(max(0,min(i['box'][2],gt[ts][2])-max(i['box'][0],gt[ts][0]))*max(0,min(i['box'][3],gt[ts][3])-max(i['box'][1],gt[ts][1]))/max(1,(gt[ts][2]-gt[ts][0])*(gt[ts][3]-gt[ts][1]))>=.5 for i in items):coarse.append(ts)
   if source!='main' and items:false.append((source,ts))
   if source=='main' and not 26.5<=ts<29.5 and items:outside.append(ts)
  lines.append(f"| 厕所图标 | YOLOE {mode}/{cpu}核 | {len(true)}/6（修订框核对） | {min(true,default='—')} | {len(false)}/{len(outside)} | {fmt_time([sum(x['seconds'] for x in xs) for key,xs in group.items() if key[0]=='main'])} |")
  details.append({'cpu':cpu,'target':'restroom','mode':mode,'geometry_hits':true,'coarse_containment_hits':coarse,'negative_false_positive_frames':false,'outside_alerts':outside,'tested_frames':len(group),'predictions':[x for x in rows if x['items']]})
(P/'metrics.json').write_text(json.dumps(details,ensure_ascii=False,indent=2))
classlines=['|事件|文字|初标（待复核）|词表|Qwen 2核|CLIP 2核|','|---:|---|---|---|---|---|'];classmetrics=[]
results={r['cpu']:r for f in sorted(P.glob('result-*.json')) for r in [json.loads(f.read_text())]}
for a in a2:
 vals=[]
 for cpu in [2,4]:
  r=results.get(cpu,{});txt=next((x for x in r.get('classification',[]) if x['id']==a['id']),{});clip=next((x for x in r.get('clip',[]) if x['id']==a['id']),{});raw=txt.get('qwen_raw','');pred='格式错误' if raw else '无结果'
  try:pred=json.loads(re.search(r'\{.*?\}',raw,re.S).group(0))['category']
  except Exception:pass
  desc=next((x.get('hits',[]) for x in r.get('descriptor',[]) if x['id']==a['id']),txt.get('descriptors',[]));d=desc[0] if desc else '未知';vals.append((d,pred,clip.get('prediction','无结果')))
  classmetrics.append({'id':a['id'],'cpu':cpu,'label':a['human_label'],'descriptor':d,'qwen':pred,'clip':clip.get('prediction','无结果')})
 classlines.append('|'+ '|'.join(map(str,[a['id'],a['text'],a['human_label'],*vals[0]]))+'|')
text='\n'.join(lines)+'\n\n# 小模型 CPU 测量报告\n\n'+ '\n'.join([
'以上奶茶目标行测的是“奈雪的茶”店名 OCR，不能当作端到端奶茶类别召回。分类能力另见33条事件测试。空缺或未实测不能视为0误报。',
'时间窗左闭右开：吉野家[5,25)共40帧，奈雪[22,31)共18帧，厕所[26.5,29.5)共6帧。主视频每0.5秒取一帧；反例每1秒一帧。',
'名字匹配：去空白及标点，单框及空间相邻双框文本上枚举长度N−1/N/N+1子串，Levenshtein≤1。同时评估相邻两框的通用空间拼接（水平向右/垂直向下、中心对齐、间距相对字框尺寸限制，精确定义见candidates函数）；原始单框命中另存metrics.json。该宽松规则允许“吉野”等缺字命中，原文见metrics.json。',
'厕所关键窗：逐帧查看原图后修订评估框（manual_review.json），仅作事后评价，不参与检测。IoU≥0.1作为几何筛选，再与标注图核对；共享草稿未修改。窗外报警可能仍为真实店招/图标，不直接称误报。',
'词表按taxonomy顺序取首个命中类；全部命中类在原始结果中。类别“茶”非常宽泛，八马茶业可能同时命中奶茶和茶叶。',
'原图仅在Modal内存解码，无本机原图抽帧。YOLOE接收1920×1080帧，full路线模型内部imgsz=960，full_native路线imgsz=1920，均保持比例缩放。OCR整帧检测上限1920。分块宽高为基础格子的1.2倍。',
'Qwen3-0.6B：CPU float32、禁用thinking、单样本贪心生成、最多28 token、固定类别顺序与JSON格式。Chinese-CLIP ViT-B/16：taxonomy定义加“的招牌或标识”作为提示，softmax top1；只用原视频按A2 understandings.payload.view精读实际视图时间/框及crop_job边距规则重建裁图（横向20%、上30%、下70%，最少12/12/24原图像素；不用VLM压缩后的JPEG）；旧best-view结果单独保留，不参与最终准确率。A2有重复实体及错读，不是独立样本分布。',
'全部分类初标待Claude复核；根据文字为主，部分错字通过同实体上下文归类。事件488是提问回显，标签未知；EUXIA/LUXIAN、植物纤维、99、较远未来等证据不足标未知。准确率仅针对这份初标。',
'2核与4核耗时均包含各步预处理/推理，不包含模型加载；OCR首帧保留冷推理。≤0.5秒仅为单组件跟帧标准，未做联合流水线持续负载测试。'])+'\n\n## 分类逐项初标\n\n'+'\n'.join(classlines)+'\n\n## 分类准确率与速度\n\n'
for cpu,r in results.items():
 rows=[x for x in classmetrics if x['cpu']==cpu]
 for method in ['descriptor','qwen','clip']:
  valid=[x for x in rows if x[method]!='无结果'];n=sum(x[method]==x['label'] for x in valid)
  text+=f'- {cpu}核 {method}：{n}/{len(valid)} = {n/len(valid):.1%}（33条应测）。\n' if valid else f'- {cpu}核 {method}：无结果。\n'
 strict=sum(1 for x in r.get('classification',[]) if x['qwen_raw'].strip().startswith('{') and x['qwen_raw'].strip().endswith('}'))
 text+=f"- {cpu}核 Qwen原始输出无Markdown围栏的JSON：{strict}/{len(r.get('classification',[]))}；语义准确率允许抽取围栏内JSON，解析失败计错。\n"
 text+=f"- {cpu}核 词表耗时：{fmt_time([x['seconds'] for x in r.get('descriptor',[])])}；Qwen耗时：{fmt_time([x['seconds'] for x in r.get('classification',[])])}；CLIP耗时：{fmt_time([x['seconds'] for x in r.get('clip',[])])}。\n"
text+='\n## 环境、版本及异常\n\n'
for cpu,r in results.items():
 text+=f"{cpu}核：帧数 {r.get('frame_counts')}；函数内部总耗时{r['elapsed_s']:.1f}秒。\n\n```json\n"+json.dumps({'versions':r['versions'],'errors':r['errors']},ensure_ascii=False,indent=2)+'\n```\n'
text+='\n模型revision及缓存状态见cache.json；固定依赖与提示见run.py/config.json。服务器版仅替换PP-OCRv4识别器，检测器保持mobile版；未测可选CLIP检测框复核。\n'
(P/'REPORT.md').write_text(text)
(P/'classification_metrics.json').write_text(json.dumps(classmetrics,ensure_ascii=False,indent=2))
print('report written',len(text))
