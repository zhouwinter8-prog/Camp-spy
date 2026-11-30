import json,sqlite3
from pathlib import Path
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[3];H=Path(__file__).parent
out={}
for name in ['merge-guangzhou-15','merge-mall']:
 p=ROOT/'runtime'/name;db=sqlite3.connect('file:'+str(p/'memory.sqlite')+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
 rows=json.loads((p/'ocr-cache.json').read_text());tracks=json.loads((p/'evaluation-export.json').read_text())['tracks']
 selected=[r for r in rows if name.endswith('mall') or 22<=r['source_ts']<=31]
 out[name]=dict(ocr=selected,tracks=[t for t in tracks if any(22<=v['source_ts']<=31 for v in t['views'])] if not name.endswith('mall') else tracks,entities=[dict(x) for x in db.execute('select * from entities')],events=[dict(x,payload=json.loads(x['payload'])) for x in db.execute('select * from events where type in ("realtime_expired","coarse_classified","grounding","alert")')])
 print(name)
 for r in selected:print(r['source_ts'],[(t['text'],round(t['confidence'],2),t.get('reflection'),[round(x) for x in t['box']]) for t in r['result']['texts']])
 files=[p/'frames'/f'{round(ts*2)+1:05d}.jpg' for ts in (range(22,32) if not name.endswith('mall') else range(0,9))];sheet=Image.new('RGB',(960,200*((len(files)+2)//3)),(35,35,35));d=ImageDraw.Draw(sheet)
 for i,f in enumerate(files):
  if f.exists():
   im=Image.open(f);im.thumbnail((320,180));sheet.paste(im,((i%3)*320,(i//3)*200));d.text(((i%3)*320,(i//3)*200+180),f.name+' source '+str((int(f.stem)-1)/2),fill='white')
 sheet.save(H/(name+'-contact.jpg'))
(H/'root-evidence.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
