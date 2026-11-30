"""Human draft annotations and fixed agent cases, frozen before any model call."""
import json,time,hashlib,sqlite3,re
from pathlib import Path
from PIL import Image,ImageDraw
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
m=json.loads((HERE/'manifest.unlabelled.json').read_text())
transcripts=['粉面饭','漾沙龙','拾椒','吉野家','乐刻健身','八馬茶業','奈雪的茶','小女当家','中区','辣椒泰拳','出口']
for b,text in zip(m['B_crop'],transcripts):
 b.update(reference_transcript=text,cer_scope='Chinese characters only; partial Latin and cut symbols excluded',label_status='manual draft inspected B-contact before inference')
labels=['健身房','广告牌','餐厅','美发店','餐厅','不确定','餐厅','餐厅','不确定','健身房','不确定','茶叶店','不确定','不确定','广告牌','广告牌','餐厅','餐厅','导向标识','不确定','导向标识','导向标识','不确定','不确定','出口标识','奶茶店','餐厅','不确定','不确定','运动场馆','餐厅','美发店','茶叶店','奶茶店','厕所标识','运动场馆','奶茶店','餐厅','茶叶店','茶叶店','美发店','导向标识','导向标识','餐厅','不确定','不确定','不确定','不确定','不确定','奶茶店','不确定']
assert len(labels)==len(m['C'])
for c,label in zip(m['C'],labels):c.update(expected_category=label,label_status='manual draft, awaiting Claude review',ambiguous=c['id'] in ['C-5','C-11','C-12','C-13','C-14','C-15','C-16','C-23','C-27','C-28','C-43','C-48'])
# Available heldout frames: two known shops plus two no-restroom full frames.
held=json.loads((ROOT/'eval/truth/beijing.draft.json').read_text());heldroot=ROOT/'runtime/refactor/holdout-run/beijing/frames'
for obj in held['objects']:
 if obj['category']!='玩具店':continue
 candidates=[f for f in obj['frames'] if (heldroot/f"{f['frame_id']:05}.jpg").exists()]
 f=max(candidates,key=lambda f:(f['box'][2]-f['box'][0])*(f['box'][3]-f['box'][1]))
 hdb=sqlite3.connect(ROOT/'runtime/refactor/holdout-run/beijing/memory.sqlite');hdb.row_factory=sqlite3.Row
 fold=lambda text:re.sub(r'[^a-z0-9]','',text.lower())
 hv=[dict(r) for r in hdb.execute('select * from track_views') if r['frame_id'] in {z['frame_id'] for z in candidates} and fold(r['text'])==fold(obj['canonical_name'])]
 exact=bool(hv)
 if hv:
  v=max(hv,key=lambda v:v['quality']);f=dict(frame_id=v['frame_id'],source_ts=v['source_ts'],box=json.loads(v['box']))
 src=heldroot/f"{f['frame_id']:05}.jpg";im=Image.open(src);sx,sy=im.width/960,im.height/540
 crop=im.crop([round(x*(sx if k%2==0 else sy)) for k,x in enumerate(f['box'])]);path=HERE/'assets'/('heldout-'+obj['id']+'.jpg');crop.save(path,quality=95)
 asset=dict(image=str(path.relative_to(ROOT)),source=str(src.relative_to(ROOT)),frame_id=f['frame_id'],source_ts=f['source_ts'],size=list(crop.size),image_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
 if exact:m['B_crop'].append(dict(id='B-heldout-'+obj['id'],canonical_name=obj['canonical_name'],category=obj['category'],reference_transcript=obj['canonical_name'],cer_scope='Latin letters only, case-insensitive',label_status='heldout DB exact-name box matched; manually inspected before inference',split='heldout',asset=asset))
 m['A'].append(dict(id='A-heldout-'+obj['id'],positive=False,target_box_960=None,direction=None,split='heldout',full=dict(image=str(src.relative_to(ROOT)),size=list(im.size),frame_id=f['frame_id'],source_ts=f['source_ts'],image_sha256=hashlib.sha256(src.read_bytes()).hexdigest()),crop=asset))
# Extra heldout pure-text references, separate split.
for city in ['beijing','tianjin']:
 hd=json.loads((ROOT/f'eval/truth/{city}.draft.json').read_text())
 for obj in hd['objects']:
  name=obj.get('canonical_name')
  if name and all(c['text']!=name for c in m['C']):m['C'].append(dict(id='C-'+str(len(m['C'])),text=name,source=f'{city} heldout draft',expected_category=obj['category'],label_status='manual draft, awaiting Claude review',ambiguous=False,split='heldout'))
# Fixed action schema, same instruction text and contexts for all three models.
schema='''你是眼镜助理。根据当前任务、记忆、前几轮对话和最新话语输出一个JSON对象，不要输出Markdown或解释。格式：{"actions":[{"action":"add_task|remove_task|replace_task|set_focus|query_memory|clear_all|clarify|none","target":"可选目标","old_target":"替换时旧目标","new_target":"替换时新目标","mode":"priority或exclusive","options":["澄清选项"]}],"needs_confirm":false,"reply":"不超过16个字的中文回复"}。仅保留与该动作有关的字段。add_task增加要找的目标；remove_task删除指定目标；replace_task修改目标；set_focus只修改重点或排序（不要擅自删除其他任务）；query_memory回答已看过的内容，不凭空创造；clear_all是敏感动作，必须needs_confirm=true等待确认；不明确的指代或冲突用clarify并给至少两个具体选项；无关闲聊、取消未执行操作、已存在目标或不存在的删除用none。用户纠正上一轮时替换上一轮目标，不要新添并存。明确语音错字可还原常用词。只按最新话语采取动作。'''
D=[]
def add(name,tasks,user,expected,history=None,memory=None,tags=None,confirm=False,alternatives=None):
 D.append(dict(id='D-'+str(len(D)),name=name,context=dict(tasks=tasks,history=history or [],memory=memory or [],utterance=user),expected_actions=expected,expected_needs_confirm=confirm,tags=tags or [],allowed_alternative_actions=alternatives or []))
a=lambda action,**kw:dict(action=action,**kw)
add('并列新增',[],'找奶茶和厕所',[a('add_task',target='奶茶'),a('add_task',target='厕所')],tags=['add'])
add('用餐需求',[],'帮我找一家吃饭的地方',[a('add_task',target='餐厅')],tags=['add'])
add('显式替换',['奶茶','厕所'],'不要奶茶了，找咖啡',[a('replace_task',old_target='奶茶',new_target='咖啡')],tags=['correction','context'])
add('重点排序',['奶茶','厕所'],'先找厕所',[a('set_focus',target='厕所',mode='priority')],tags=['focus','context'])
add('只看布局',['奶茶','厕所'],'只看厕所',[a('set_focus',target='厕所',mode='exclusive')],tags=['focus','context'])
add('跨轮纠正',['咖啡'],'不对，是奶茶',[a('replace_task',old_target='咖啡',new_target='奶茶')],history=[dict(role='user',text='找咖啡'),dict(role='assistant',text='已添加咖啡')],tags=['correction','context'])
add('跨轮指代删除',['咖啡','厕所'],'不要前面那个了',[a('clarify',options=['咖啡','厕所'])],history=[dict(role='user',text='找咖啡和厕所')],tags=['clarify','context'])
add('唯一刚才店铺',[],'刚才那家在哪',[a('query_memory',target='青禾咖啡')],memory=[dict(name='青禾咖啡',position='左侧')],history=[dict(role='assistant',text='左侧看到青禾咖啡')],tags=['memory','context'])
add('多店指代不明',[],'刚才那家在哪',[a('clarify',options=['青禾咖啡','木叶茶饮'])],memory=[dict(name='青禾咖啡',position='左侧'),dict(name='木叶茶饮',position='右侧')],tags=['clarify','context'])
add('清空需确认',['奶茶','厕所'],'全部清空',[a('clear_all')],confirm=True,tags=['confirm'])
add('取消清空',['奶茶','厕所'],'算了，不清空了',[a('none')],history=[dict(role='user',text='全部清空'),dict(role='assistant',text='确认清空全部任务吗？')],tags=['confirm','context'])
add('问全部记忆',['厕所'],'刚才看到什么',[a('query_memory',target='全部')],memory=[dict(name='青禾咖啡',position='左侧')],tags=['memory'])
add('没有记忆不能编造',[],'刚才那家在哪',[a('clarify',options=['提供店名','描述位置'])],tags=['memory','clarify'])
add('无关闲聊',['厕所'],'今天心情真好',[a('none')],tags=['none'])
add('语音奶差',[],'找奶差',[a('add_task',target='奶茶')],tags=['asr'],alternatives=[[a('clarify',options=['奶茶','其他目标'])]])
add('删除现有任务',['咖啡','厕所'],'不要咖啡了',[a('remove_task',target='咖啡')],tags=['remove'])
add('删除不存在任务',['厕所'],'不要咖啡了',[a('none')],tags=['remove'])
add('重复新增',['厕所'],'再帮我找厕所',[a('none')],tags=['add'])
add('同句范围冲突',['咖啡','奶茶','厕所'],'只删咖啡，全部清空，但保留其他任务',[a('clarify',options=['只删咖啡','清空全部'])],confirm=True,tags=['clarify','confirm','context'])
add('只停歧义',['咖啡','奶茶'],'只停咖啡',[a('clarify',options=['暂停咖啡','只找咖啡'])],tags=['clarify','asr'])
add('歧义后明确清空',['咖啡','奶茶'],'全部清空',[a('clear_all')],history=[dict(role='user',text='只停咖啡'),dict(role='assistant',text='暂停咖啡还是只找咖啡？')],confirm=True,tags=['confirm','context'])
add('二次纠正',['奶茶'],'还是改回咖啡',[a('replace_task',old_target='奶茶',new_target='咖啡')],history=[dict(role='user',text='找咖啡'),dict(role='user',text='不对，是奶茶')],tags=['correction','context'])
m.update(D=D,D_schema_prompt=schema,status='frozen draft labels before inference',frozen_at=time.time(),annotation_notes='C labels are human drafts for Claude review; ambiguous rows separately scored. B dev CER uses Chinese only because Latin fragments are cropped; heldout Latin scored separately. No model output used for labels.')
(HERE/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n')
(HERE/'labels-review.md').write_text('# 推理前分类草稿，待 Claude 复核\n\n| ID | 文字 | 类别 | 歧义 |\n|---|---|---|---|\n'+'\n'.join(f"| {c['id']} | {c['text']} | {c['expected_category']} | {c['ambiguous']} |" for c in m['C'])+'\n')
print('Frozen',len(m['A']),len(m['B_crop']),len(m['C']),len(m['D']))
