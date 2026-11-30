import pathlib,json,statistics,re,datetime
P=pathlib.Path(__file__).parent
results={n:json.loads((P/f'result-{n}.json').read_text()) for n in [2,4]}
metrics=json.loads((P/'metrics.json').read_text());cm=json.loads((P/'classification_metrics.json').read_text());a2=json.loads((P/'a2.json').read_text());tax=json.loads((P/'taxonomy.json').read_text());cfg=json.loads((P/'config.json').read_text())
def label(raw):
 try:return json.loads(re.search(r'\{.*?\}',raw,re.S).group(0))['category']
 except Exception:return '格式错误'
text='\n## 三目标结果与边界\n\n'
for target in [t['name'] for t in cfg['targets'][:2]]:
 xs=[x for x in metrics if x['target']==target and x['tested_window']==x['window_total']];best=max(xs,key=lambda x:x['within_hits']);text+=f"- {target}：最高窗内覆盖 {best['within_hits']}/{best['window_total']}，配置 {best['config']}，{best['cpu']}核。这表示OCR文本覆盖，不是端到端类别完成率。\n"
text+='- 厕所：全部检测候选须与实际男女图标核对；导向牌文字、中区文字、箭头或其他店招上的检测框均不计命中。草稿位置修订与目视记录见 manual_review.json。\n'
for x in metrics:
 if x['target']=='restroom':text+=f"- {x['cpu']}核 {x['mode']}：图标精定位{len(x['geometry_hits'])}/6；包含至少一半图标区域的粗候选{len(x.get('coarse_containment_hits',[]))}/6。整块导向牌包含图标不等于框住图标，不计入精定位。\n"
text+='\n## 单组件速度与0.5秒间隔\n\n|配置|核数|中位耗时(s)|相对0.5秒|说明|\n|---|---:|---:|---:|---|\n'
for n,r in results.items():
 for c in ['960','1920','tiles2x2','tiles3x2','server_rec1920']:
  xs=[x['seconds'] for x in r['ocr'] if x['source']=='main' and x['config']==c]
  if xs:
   t=statistics.median(xs);text+=f'|OCR {c}|{n}|{t:.3f}|{t/.5:.2f}倍|'+('中位数跟得上' if t<=.5 else '中位数跟不上')+f'；样本{len(xs)}帧'+'|\n'
 for mode in ['full','ocr_proposal','ocr_board','full_native']:
  total=[]
  for ts in [i*.5 for i in range(80)]:
   v=sum(x['seconds'] for x in r['detector'] if x['source']=='main' and x['ts']==ts and x['mode']==mode)
   if mode in ['ocr_proposal','ocr_board']:v+=next((x['seconds'] for x in r['ocr'] if x['source']=='main' and x['ts']==ts and x['config']=='1920'),0)
   total.append(v)
  t=statistics.median(total);text+=f'|YOLOE {mode}|{n}|{t:.3f}|{t/.5:.2f}倍|'+('含前置1920 OCR及全部候选检测，未生成候选按0检测耗时' if mode in ['ocr_proposal','ocr_board'] else '检测器独立耗时')+'|\n'
 text+=f"|词表|{n}|{statistics.median([x['seconds'] for x in r['descriptor'] if isinstance(x['id'],int)]):.6f}|—|不包含OCR|\n"
text+='\n耗时是本次容器的实测，不外推手机性能。没有做四组件联合持续负载测试。主表OCR候选路线耗时为检测器耗时，无候选帧为0；上表补入前置OCR。\n'
text+='\n## 五条指定品牌探针（不混入33条事件）\n\n|文字|测试标签|词表首类/全部命中|Qwen 2核|Qwen 4核|\n|---|---|---|---|---|\n'
for p in json.loads((P/'probes.json').read_text()):
 hit=[k for k,v in tax.items() if any(d.lower() in p['text'].lower() for d in v['descriptors'])];pred=[]
 for n in [2,4]:
  rr=next((x for x in results[n].get('probes',[]) if x['id']==p['id']),None);pred.append(label(rr['qwen_raw']) if rr else '未测')
 text+='|'+'|'.join([p['text'],p['human_label'],('/'.join(hit) if hit else '未知'),*pred])+'|\n'
text+='\n这些是任务指定的测试输入，未写入检测或OCR算法。词表“茶”会覆盖“八马茶业”；完整命中类同时包含奶茶店和茶叶店。\n'
text+='\n## CLIP提示模板及文本缓存对照\n\n|核数|配置|准确率（初标）|单图中位/最大(s)|一次文本编码(s)|\n|---:|---|---:|---:|---:|\n'
for n,r in results.items():
 gold={a['id']:a['human_label'] for a in a2}
 for field,title in [('clip','taxonomy定义+的招牌或标识，逐图编码文字'),('clip_simple','类别+的招牌，缓存文字')]:
  rows=r.get(field,[]);correct=sum(x['prediction']==gold[x['id']] for x in rows);times=[x['seconds'] for x in rows]
  if times:text+=f"|{n}|{title}|{correct}/{len(rows)}|{statistics.median(times):.3f}/{max(times):.3f}|{r.get('simple_text_setup_s',0):.3f}（仅缓存配置）|\n"
text+='\n两个配置的裁图、模型和类别相同；提示内容与文字缓存策略同时改变，因此速度差不能单独归因于提示。缓存配置还需一次文本编码，按33图摊销可在单图耗时上加setup/33。CLIP用CPU float32，未量化。\n'
text+='\n## 分类诊断（初标待Claude复核）\n\n'
for n in [2,4]:
 rows=[x for x in cm if x['cpu']==n]
 for method in ['descriptor','qwen','clip']:
  known=[x for x in rows if x['label']!='未知'];correct=sum(x[method]==x['label'] for x in known);tp=sum(x[method]=='奶茶店' and x['label']=='奶茶店' for x in rows);fp=sum(x[method]=='奶茶店' and x['label']!='奶茶店' for x in rows);fn=sum(x[method]!='奶茶店' and x['label']=='奶茶店' for x in rows)
  text+=f'- {n}核 {method}：剔除未知后 {correct}/{len(known)}；奶茶二分类 TP={tp}、FP={fp}、FN={fn}。这33条初标只有1条奶茶正例。\n'
text+='\n## 服务器识别器停止线与缺失样本\n\n'
for n,r in results.items():
 rows=[x for x in r['ocr'] if x['config']=='server_rec1920'];main=[x for x in rows if x['source']=='main']
 text+=f"- {n}核：主视频实测{len(main)}/80帧，最后时间{max([x['ts'] for x in main],default='未测')}s；反例{sum(x['source']!='main' for x in rows)}/19帧。触及预设停止线后不启动新帧，未测帧不计为漏检或零误报。\n"
common=set(x['ts'] for x in results[2]['ocr'] if x['config']=='server_rec1920' and x['source']=='main')&set(x['ts'] for x in results[4]['ocr'] if x['config']=='server_rec1920' and x['source']=='main')
for n,r in results.items():
 times=[x['seconds'] for x in r['ocr'] if x['config']=='server_rec1920' and x['source']=='main' and x['ts'] in common]
 if times:text+=f"- 相同{len(common)}帧交集：{n}核中位{statistics.median(times):.3f}s、最大{max(times):.3f}s；各自全体样本的速度分布不能直接当作同帧加速比。\n"
text+='\n## 错读与失败样例\n\n'
for n,r in results.items():
 for example in cfg['failure_examples']:
  conf,ts=example['config'],example['ts']
  row=next((x for x in r['ocr'] if x['source']=='main' and x['config']==conf and x['ts']==ts),None)
  if row:text+=f"- {n}核 {conf} {ts:g}s：原文 {json.dumps([i['text'] for i in row['items']],ensure_ascii=False)}。\n"
text+='\nOCR分框的“奈雪”“的茶”通过通用相邻双框拼接计入整名覆盖；若严格限制单框，命中另见metrics.json的single_box_window_hits。英语后缀误读与汉字缺失均保留原文。\n'
text+='\n初标依据文字及必要的同实体上下文；226/248是反射拉丁误读，488是提问回显，101/559/663等证据或语义含糊。文字与图像可见信息不完全相同，不能把这份初标准确率直接当作纯图像能力上限；请协调Claude优先复核这些事件。\n'
text+='\n## 标注图与复核入口\n\n'
for target,times in cfg['evidence_by_target'].items():
 for ts in times:text+=f'- [{target} {ts:g}s](annotated-{target}-4-{ts}.jpg)\n'
text+='- [33条A2裁图联系表（按事件编号）](evidence-4-a2-contact-exact.jpg)\n- [原生1920检测出框联系表](evidence-4-native-contact.jpg)\n- [检测器出框帧联系表](evidence-4-detector-contact.jpg)\n- [反例误报裁图（楼层、出口、交通牌）](evidence-4-negative-detections.jpg)\n- [OCR整牌路线出框联系表](evidence-4-board-contact.jpg)\n\nOCR整牌候选规则：通用导向词锚点，中心纵距≤2倍锚点字高、横距≤20倍字高，取所有邻近OCR框的包围框加1字高边距，IoU≥0.7去重，最多5候选。算法不使用目标坐标、品牌或时间。单词外扩路线另保留。\n\n所有分类标签仍为初标，未声称Claude已经复核。33条原事件、文字、精读时实际视图时间/框与证据保存在a2.json；旧best-view CLIP数据保留在previous_best_view_clip，旧数据集在a2_previous_best_view.json，不用于最终CLIP准确率；taxonomy副本保持原顺序。\n'
text+='\n## 固定模型版本与数据指纹\n\n'
cache=json.loads((P/'cache.json').read_text())
text+='- PP-OCR：RapidOCR内置PP-OCRv4 mobile检测/识别，方向分类为ch_ppocr_mobile_v2.0_cls；服务器补测仅替换为PP-OCRv4 rec_server。完整ONNX SHA256见result-*.json model_sha256/server_rec。\n'
text+=f"- Qwen3-0.6B revision：{cache['qwen']['revision']}；Chinese-CLIP ViT-B/16 revision：{cache['clip']['revision']}。\n"
text+='- YOLOE：Ultralytics 8.3.221，yoloe-11s-seg.pt；文本编码mobileclip_blt.ts；权重SHA256见result-*.json。服务器rec来源SWHL/RapidOCR revision 1cfba2e90fc938db55889873735088de210cc173。\n'
text+='- 主视频SHA256：'+str(results[2].get('source_sha256',{}).get('main','见truth.json'))+'；对照草稿source_sha256应相同。反例指纹同见source_sha256。\n'
text+='- 不同调用未固定物理主机型号，核心数对比是本次Modal分配下的观察；不能据此推断严格因果加速比。补测CPU型号另存supplemental_hardware，不能代替原主测主机。\n'
text+='\n## 费用、异常与清理\n\n'
for n,r in results.items():text+=f"- {n}核：主测 {r['elapsed_s']:.1f}s，分类补跑 {r.get('classification_recovery_elapsed_s',0):.1f}s，精确裁图CLIP补跑 {r.get('exact_clip_elapsed_s',0):.1f}s，服务器识别器及反例候选补测 {r.get('supplemental_elapsed_s',0):.1f}s，OCR整牌候选补测 {r.get('board_elapsed_s',0):.1f}s，原生1920检测补测 {r.get('native_elapsed_s',0):.1f}s。\n"
text+='- 首次源码未打包导致容器导入失败；一次未硬限制CPU的启动被停止；一次OCR最短边错误放大被停止。上述运行均不纳入测量，但费用计入总额。2核分类默认main缓存定位失败，改显式固定revision后单独补跑；失败trace保留于result-2.json historical_errors。\n'
text+='- 开跑预算与后续修订见BUDGET.md；无GPU，无自动重试，所有调用串行。缓存只存独立Modal Volume，模型和原始帧未下载到本机。\n'
if (P/'cleanup.json').exists():
 cl=json.loads((P/'cleanup.json').read_text());text+='\n```json\n'+json.dumps(cl,ensure_ascii=False,indent=2)+'\n```\n'
if (P/'billing_after.json').exists():
 before=json.loads((P/'billing_before.json').read_text());after=json.loads((P/'billing_after.json').read_text());b=sum(float(x['cost']) for x in before if x.get('description') in ['irisview-small-models','irisview-small-models-cache']);a=sum(float(x['cost']) for x in after if x.get('description') in ['irisview-small-models','irisview-small-models-cache']);text+=f'\n截至账单查询时，本任务App及独立缓存已入账增量 **${a-b:.8f}**（含失败尝试；上限$0.50）。账单存在延迟，未入账部分不能当作零；资源硬上限与阶段预算见BUDGET.md。独立缓存Volume清理结果见上。\n'
if (P/'delivery_receipt.json').exists():text+='\nMacBook交付：'+json.dumps(json.loads((P/'delivery_receipt.json').read_text()),ensure_ascii=False)+'\n'
with (P/'REPORT.md').open('a') as f:f.write(text)
print('append complete')
