import sqlite3,json
from pathlib import Path
from PIL import Image,ImageDraw
from assistant.config import ROOT
from eval.diagnostics.tile_tools.tiles import board_tiles
out=ROOT/'runtime/tile-verify-fix/offline';out.mkdir(parents=True,exist_ok=True)
c=sqlite3.connect(ROOT/'runtime/unify-a2/live/memory.sqlite');c.row_factory=sqlite3.Row
spec=[('p1','t00025',48,True,True),('p2','t00019',53,True,True),('p3','t00028',55,False,True),('p4','t00028',57,False,True),('n1','t00027',61,False,False),('n2','t00027',62,False,False),('n3','t00028',53,False,False),('n4','t00028',54,False,False)]
cases=[];cards=[]
for key,tid,frame,eventbox,positive in spec:
 row=dict(c.execute('select * from track_views where track_id=? and frame_id=?',(tid,frame)).fetchone());view=dict(row,box=json.loads(row['box']),original_path=str(ROOT/f'runtime/unify-a2/live/originals/{frame:05}.jpg'))
 origin='track_views.box'
 if eventbox:
  events=[json.loads(r[0]) for r in c.execute("select payload from events where type='board_precise_job'")]
  view.update(next(e['view'] for e in events if e['track_id']==tid and e['view']['frame_id']==frame));origin='board_precise_job.view.box (production expanded board), matched track_views id '+str(row['id'])
 tiles=board_tiles(view)
 for tile in tiles:
  path=out/f'{key}-{tile["index"]}.jpg';path.write_bytes(tile.pop('jpeg'));tile['path']=str(path.relative_to(ROOT))
  im=Image.open(path);im.thumbnail((320,210));card=Image.new('RGB',(330,245),'#333333');card.paste(im,(5,25));ImageDraw.Draw(card).text((5,5),f'{key} / {tile["index"]} / frame {frame}',fill='white');cards.append(card)
 cases.append(dict(id=key,track_view_id=row['id'],track_id=tid,frame_id=frame,box_source=origin,view=view,positive=positive,tiles=tiles))
canvas=Image.new('RGB',(1320,245*((len(cards)+3)//4)),'#222222')
for i,card in enumerate(cards):canvas.paste(card,(i%4*330,i//4*245))
canvas.save(out/'contact.jpg');(out/'unannotated.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2))
print([(c['id'],len(c['tiles'])) for c in cases])
