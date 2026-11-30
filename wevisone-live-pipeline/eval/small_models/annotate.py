from PIL import Image,ImageDraw,ImageFont
import pathlib,json
P=pathlib.Path(__file__).parent
font=ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',23)
g=json.loads((P/'truth.json').read_text());cfg=json.loads((P/'config.json').read_text())
for cpu in [2,4]:
 f=P/f'result-{cpu}.json'
 if not f.exists():continue
 r=json.loads(f.read_text())
 for target,times in json.loads((P/'config.json').read_text())['evidence_by_target'].items():
  obj=next(o for o in g['objects'] if o['id']==target)
  for ts in times:
   fp=P/f'evidence-{cpu}-{ts}.jpg'
   display_modes=['full','ocr_proposal']
   if target=='restroom':
    variant='native' if cfg.get('restroom_evidence_mode')=='full_native' else 'board'
    if (P/f'evidence-{cpu}-{variant}-{ts}.jpg').exists():fp=P/f'evidence-{cpu}-{variant}-{ts}.jpg';display_modes+=['full_native' if variant=='native' else 'ocr_board']
   if not fp.exists():continue
   im=Image.open(fp);canvas=Image.new('RGB',(im.width,im.height+180),'#101827');canvas.paste(im,(0,0));d=ImageDraw.Draw(canvas)
   tr=next((x for x in obj['frames'] if x['source_ts']==ts),None);near=[]
   if tr:
    gt=[v*2 for v in tr['box']]
    if target=='restroom' and (P/'manual_review.json').exists():gt=json.loads((P/'manual_review.json').read_text())['restroom_boxes_1920'][str(ts)]
    d.rectangle(gt,outline='#ffe600',width=3)
    for row in r['ocr']:
     if row['config']!='1920' or row['source']!='main' or row['ts']!=ts:continue
     for item in row['items']:
      pts=item['box'];x1=min(x[0] for x in pts);y1=min(x[1] for x in pts);x2=max(x[0] for x in pts);y2=max(x[1] for x in pts)
      if min(x2,gt[2])>max(x1,gt[0]) and min(y2,gt[3])>max(y1,gt[1]):near.append(item['text'])
   det=[i for row in r['detector'] if row['source']=='main' and row['ts']==ts and row['mode'] in display_modes for i in row['items']]
   texts=[f"{obj.get('canonical_name',target)} | {ts:g}s | Modal {cpu}核 CPU",'黄框：人工目标范围（非模型结果，厕所框已目视修订）；绿框：OCR；红框：YOLOE；蓝框：OCR整牌候选',('目标范围相交OCR：'+' / '.join(near))[:110],f'图示路线厕所候选框：{len(det)}（'+','.join(display_modes)+'）；全部置信度见原始 JSON。']
   for n,line in enumerate(texts):d.text((15,im.height+8+n*40),line,font=font,fill='white')
   canvas.save(P/f'annotated-{target}-{cpu}-{ts}.jpg',quality=82)
print('annotated')
