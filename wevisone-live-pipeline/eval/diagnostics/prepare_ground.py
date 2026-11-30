"""Causal replay of A2 DB views; shared current-frame board trigger, original JPEGs."""
import json,sqlite3
from pathlib import Path
from assistant.config import ROOT
from assistant.perception.tracking import group_detections
from assistant.perception.ground_trigger import trigger
from assistant.understanding.text_classifier import TAXONOMY
out=ROOT/'runtime/restore-ground/offline';out.mkdir(parents=True,exist_ok=True)
base=ROOT/'runtime/unify-a2/live';db=sqlite3.connect(base/'memory.sqlite');db.row_factory=sqlite3.Row
frames={f['frame_id']:f for f in json.loads((base/'ocr-cache.json').read_text())}
rows={}
for row in db.execute('select * from track_views order by frame_id,id'):rows.setdefault(row['frame_id'],[]).append(dict(row))
class_events=[]
for row in db.execute("select at,type,payload from events where type in ('coarse_classified','understanding_recorded') order by at"):
 e=json.loads(row['payload']);classification=e.get('classification') if row['type']=='coarse_classified' else e.get('evidence',{}).get('classification')
 if classification:class_events.append((row['at'],e['track_id'],classification))
# Category comes from the declared diagnostic task, never a production scene constant.
category=next(c for c,spec in TAXONOMY.items() if 'restroom sign' in spec.get('queries',[]))
intents=[dict(id=1,rule=dict(categories=[category]))]
tracks={};classes={};index=0;samples=[];trigger_log=[]
for fid,frame in sorted(frames.items()):
 available=max((r['available'] for r in rows.get(fid,[])),default=frame['received'])
 while index<len(class_events) and class_events[index][0]<=available:
  _,tid,value=class_events[index];classes[tid]=value;index+=1
 groups=group_detections(frame['result']['texts'])
 for row in rows.get(fid,[]):
  view=dict(row,box=json.loads(row['box']),original_path=frame['original_path'],original_size=frame['original_size'])
  match=next((g for g in groups if g['box']==view['box']),{})
  view['parts']=match.get('parts',[])
  t=tracks.setdefault(row['track_id'],dict(track_id=row['track_id'],kind='text',views=[]));t['views'].append(view)
 request=trigger(frame,tracks,intents,classes)
 ts=frame['source_ts'];trigger_log.append(dict(frame_id=fid,source_ts=ts,triggered=bool(request),board_track_ids=(request or {}).get('board_track_ids',[])))
 if request and 0<=ts<31 or 31<=ts<40:
  samples.append(dict(frame_id=fid,source_ts=ts,original_path=frame['original_path'],queries=[q for q in TAXONOMY[category]['queries']],triggered=bool(request),board_track_ids=(request or {}).get('board_track_ids',[]),positive_window=23<=ts<31,required_window=26.5<=ts<=29.5,negative=not 23<=ts<31,negative_forced=not bool(request)))
result=dict(status='draft',source='unify-a2/live track_views + matching OCR parts; historical causal classifications by available time',task_category=category,trigger_log=trigger_log,samples=samples)
(out/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print([(s['source_ts'],s['triggered'],s['positive_window']) for s in samples]);print('sample count',len(samples),'negative count',sum(s['negative'] for s in samples))
