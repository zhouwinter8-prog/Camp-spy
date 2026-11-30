"""Native presentation state. Old boxes never attach to a newer moving view."""
import json

def crop_focus(view):
 # Same padding as crop_job; normalized target coordinates inside the evidence crop.
 width,height=view.get('original_size',(960,540)) if view.get('original_path') else (960,540)
 b=[x*width/960 if i%2==0 else x*height/540 for i,x in enumerate(view['box'])]
 w,h=b[2]-b[0],b[3]-b[1]
 crop=[round(max(0,b[0]-max(12,w*.2))),round(max(0,b[1]-max(12,h*.3))),round(min(width,b[2]+max(12,w*.2))),round(min(height,b[3]+max(24,h*.7)))]
 return [max(0,min(1,(x-crop[i%2])/max(1,crop[2+i%2]-crop[i%2]))) for i,x in enumerate(b)]

def overlay_state(tracks,precise,hint_records,intents,source_ts,max_age=1.5):
 highlights=[];tasks=[];records=list(hint_records)
 for intent in intents:
  matches=[r for r in records if r['intent_id']==intent['id']]
  confirmed=[r for r in matches if r['outcome']=='confirmed']
  pending=[r for r in matches if r['outcome']=='pending']
  name=json.loads(intent['rule']).get('canonical_contains') if isinstance(intent['rule'],str) else intent['rule'].get('canonical_contains')
  task=dict(id=intent['id'],label=name or intent['kind'],status='已找到' if confirmed else '待确认' if pending else '寻找中',confirmed=bool(confirmed))
  if confirmed:
   latest=max(confirmed,key=lambda r:r.get('resolved_at',r['created']));entity=precise.get(latest.get('entity_id'),precise.get(latest['track_id'],{}))
   task.update(name=entity.get('canonical_name',''),source_ts=entity.get('source_ts',latest['source_ts']))
  tasks.append(task)
 for tid,track in tracks.items():
  if not track.get('views'):continue
  view=track['views'][-1]
  # A decoded camera frame can lag the newest ingest. Never use a future box.
  eligible=[v for v in track['views'] if 0<=source_ts-v['source_ts']<=max_age]
  if not eligible:continue
  view=eligible[-1];related=[r for r in records if (r.get('entity_id',r['track_id'])==track.get('entity_id',tid) or r.get('board_id') and r.get('board_id')==track.get('board_id')) and r['outcome'] in ('confirmed','pending')]
  if not related:continue
  confirmed=any(r['outcome']=='confirmed' for r in related);record=next((r for r in related if r['outcome']=='confirmed'),related[-1]);entity=precise.get(record.get('entity_id'),precise.get(track.get('entity_id',tid),precise.get(tid,{})))
  label=entity.get('canonical_name','') if confirmed else related[-1].get('coarse_text','候选')
  highlights.append(dict(track_id=tid,box=view.get('board_box',view['box']) if record.get('board_id') else view['box'],source_ts=view['source_ts'],stage='confirm' if confirmed else 'hint',label=label,age_s=source_ts-view['source_ts']))
 highlights.sort(key=lambda h:(h['stage']!='confirm',h['age_s']))
 return dict(highlights=highlights[:3],tasks=tasks)
