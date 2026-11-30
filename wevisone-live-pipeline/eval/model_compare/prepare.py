"""Freeze shared inputs from existing truth/cache; never write outside this folder."""
import hashlib,json,sqlite3,time,math
from pathlib import Path
from PIL import Image,ImageDraw
from assistant.perception.tracking import normalize,text_similarity,area
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent
(OUT/'assets').mkdir(exist_ok=True)
truth=json.loads((ROOT/'eval/truth/ground_truth.draft.json').read_text());taxonomy=json.loads((ROOT/'assistant/understanding/taxonomy.json').read_text())
base=ROOT/'runtime/unify-a2/live';db=sqlite3.connect(base/'memory.sqlite');db.row_factory=sqlite3.Row
views=[dict(r) for r in db.execute('select * from track_views')]
for v in views:v['box']=json.loads(v['box'])
frames={f['frame_id']:f for f in json.loads((base/'ocr-cache.json').read_text())}
restore=json.loads((ROOT/'eval/truth/restore_ground.draft.json').read_text())
assets=[]
def save_crop(key,fid,box):
 original=Path(frames[fid]['original_path']);im=Image.open(original);scale=[im.width/960,im.height/540]
 pixel=[max(0,min(im.width if k%2==0 else im.height,round(x*scale[k%2]))) for k,x in enumerate(box)]
 crop=im.crop(pixel);path=OUT/'assets'/f'{key}.jpg';crop.save(path,quality=95)
 return dict(image=str(path.relative_to(ROOT)),source=str(original.relative_to(ROOT)),frame_id=fid,source_ts=frames[fid]['source_ts'],box_960=box,image_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),size=list(crop.size))
def full(fid):
 p=Path(frames[fid]['original_path']);return dict(image=str(p.relative_to(ROOT)),frame_id=fid,source_ts=frames[fid]['source_ts'],image_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),size=list(Image.open(p).size))
# All task wording is fixed before inference; both VLMs receive identical words.
prompts=dict(A1='Locate the instances that match the following description: restroom sign.',A2='图中有没有卫生间/厕所的标志？有的话箭头指向哪？只回答 有/没有/看不清 和方向。',B_crop='detect all the word in the box format',B_full='列出画面中所有店铺招牌的名字。只输出JSON字符串数组，不要推测看不清的名字。')
A=[]
positive_ids=[int(fid) for fid,b in restore['target_boxes_960'].items() if b[1]>0]
positive_ids=[positive_ids[round(i*(len(positive_ids)-1)/3)] for i in range(4)]
direction=next(o for o in truth['objects'] if o['category']=='导向标识')
for i,fid in enumerate(positive_ids):
 target=restore['target_boxes_960'][str(fid)]
 # Nearest/widest current text view provides the board; no layout coordinates.
 vv=[v for v in views if v['frame_id']==fid]
 candidate=min(vv,key=lambda v:abs((v['box'][1]+v['box'][3])/2-(target[1]+target[3])/2))
 from assistant.perception.board_icon import board_view
 tracks={}
 for v in views:
  if v['frame_id']<=fid:
   t=tracks.setdefault(v['track_id'],dict(track_id=v['track_id'],kind='text',views=[]));t['views'].append(v)
 bv=board_view(tracks[candidate['track_id']],dict(candidate,frame_path=frames[fid]['frame_path']),tracks)
 crop=save_crop(f'A-pos-{i}',fid,bv['box']);A.append(dict(id=f'A-pos-{i}',positive=True,target_box_960=target,direction='直行',full=full(fid),crop=crop,board_track_id=candidate['track_id']))
# Negatives chosen outside all annotated target-presence frames, half early/late.
rest=next(o for o in truth['objects'] if o['id']=='restroom');present={f['frame_id'] for f in rest['frames']}
absent=[fid for fid in frames if fid not in present];halves=[absent[:len(absent)//2],absent[len(absent)//2:]]
negative_ids=[group[round(i*(len(group)-1)/3)] for group in halves for i in range(4)]
for i,fid in enumerate(negative_ids):
 vv=[v for v in views if v['frame_id']==fid]
 # Include existing text-bearing sign crops; fallback to same corridor frame.
 if vv:
  v=max(vv,key=lambda v:v['quality']);crop=save_crop(f'A-neg-{i}',fid,v['box'])
 else:crop=full(fid)
 A.append(dict(id=f'A-neg-{i}',positive=False,target_box_960=None,direction=None,full=full(fid),crop=crop))
B=[]
for obj in truth['objects']:
 name=obj.get('canonical_name')
 if not name or obj.get('level')!='must' or obj['id']=='restroom':continue
 possible=[]
 allowed={f['frame_id'] for f in obj['frames']}
 for v in views:
  if v['frame_id'] not in allowed or not normalize(v['text']):continue
  fold=lambda text:text.translate(str.maketrans('馬業龍','马业龙'))
  sim=text_similarity(fold(v['text']),fold(name))
  if normalize(fold(name)) in normalize(fold(v['text'])) or normalize(fold(v['text'])) in normalize(fold(name)) or sim>.6:
   possible.append((sim,math.log(1+v['quality']),v))
 if not possible:continue
 _,_,v=max(possible,key=lambda a:a[:2]);asset=save_crop('B-'+obj['id'],v['frame_id'],v['box'])
 B.append(dict(id='B-'+obj['id'],truth_object_id=obj['id'],canonical_name=name,category=obj['category'],reference_transcript=None,db_text=v['text'],asset=asset))
Bfull=[]
shop_ids={o['id'] for o in truth['objects'] if o.get('canonical_name') and o['category'] not in ['导向标识','出口标识','厕所指引（直行）']}
allids=sorted(frames)
for i in range(5):
 fid=allids[round(i*(len(allids)-1)/4)]
 expected=[dict(id=o['id'],name=o['canonical_name']) for o in truth['objects'] if o['id'] in shop_ids and any(f['frame_id']==fid for f in o['frames'])]
 Bfull.append(dict(id=f'B-full-{i}',asset=full(fid),expected_shops=expected))
# All stored precise texts + target names + prior draft regression vocabulary.
texts=[]
for r in db.execute("select payload from events where type='understanding_recorded'"):
 e=json.loads(r[0]);text=' '.join(e.get('evidence',{}).get('ocr_labels',[])).strip()
 if text:texts.append(dict(text=text,source='A2 understanding_recorded',track_id=e['track_id']))
for o in truth['objects']:
 if o.get('canonical_name'):texts.append(dict(text=o['canonical_name'],source='draft truth canonical name',truth_category=o['category']))
for item in json.loads((ROOT/'eval/truth/text_classification.draft.json').read_text())['items']:
 texts.append(dict(text=item['text'],source='existing classification draft',prior_draft_category=item['expected']))
C=[];seen=set()
for t in texts:
 if t['text'] in seen:continue
 seen.add(t['text']);C.append(dict(id='C-'+str(len(C)),**t,expected_category=None,label_status='pending manual draft'))
manifest=dict(status='draft, labels must be frozen before inference',prepared_at=time.time(),source_truth='eval/truth/ground_truth.draft.json',prompts=prompts,A=A,B_crop=B,B_full=Bfull,C=C,taxonomy=taxonomy,heldout_notes='frozen*.json are source-code freeze receipts, not annotated videos. Additional available heldout frames assessed separately; no heldout tuning.')
(OUT/'manifest.unlabelled.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
# Compact contacts for human draft transcription and presence checking.
for key,entries in [('A',[dict(id=a['id'],asset=a['crop']) for a in A]),('B',B)]:
 cards=[]
 for e in entries:
  im=Image.open(ROOT/e['asset']['image']);im.thumbnail((350,190));card=Image.new('RGB',(360,230),'#333');card.paste(im,(5,30));ImageDraw.Draw(card).text((5,5),e['id'],fill='white');cards.append(card)
 can=Image.new('RGB',(1440,230*((len(cards)+3)//4)),'#222')
 for i,card in enumerate(cards):can.paste(card,(i%4*360,i//4*230))
 can.save(OUT/'assets'/f'{key}-contact.jpg')
(OUT/'product-before.json').write_text(json.dumps({str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in list((ROOT/'assistant').rglob('*'))+[ROOT/'config.yaml',ROOT/'ARCHITECTURE.md'] if p.is_file() and '__pycache__' not in str(p)},indent=2))
print('A',len(A),'B crops',len(B),'B full',len(Bfull),'C',len(C));print([(x['id'],x['text']) for x in C])
