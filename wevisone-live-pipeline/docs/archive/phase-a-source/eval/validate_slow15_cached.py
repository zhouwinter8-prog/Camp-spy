"""Offline structural validation only; no fresh model predictions or video inference."""
import json,sys,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tracking import Tracker,text_similarity
from text_classifier import confirmation_supported
from scheduling import departure_source
folder=ROOT/'runtime/slow15';folder.mkdir(exist_ok=True)
cache=json.loads((ROOT/'runtime/native-tasks/live/ocr-cache.json').read_text());tracker=Tracker();classified={};classify_count=0
for f in cache:
 for _,t,payload in tracker.update(f,f['result']['texts']):
  if not payload.get('view') or t['first_readable'] is None:continue
  eid=t.get('entity_id',t['track_id']);text=t['views'][-1]['text']
  if not any(text_similarity(text,x)>=.55 for x in classified.get(eid,[])):
   classified.setdefault(eid,[]).append(text);classify_count+=1
# Use actual existing held-out OCR/model records. These are text-only regression
# cases, not a new held-out video evaluation and not fresh classifier scoring.
items=[]
for p in sorted((ROOT/'runtime/refactor2/holdout-run').glob('*/evaluation-export.json')):
 data=json.loads(p.read_text())
 for r in data.get('classifications',[]):
  c=r['classification'];text=c.get('text') or r.get('view',{}).get('text','')
  if text in ['LEGO','Tabi','Roca','BEAUTY&SALON','女洗手间','小心地滑','便后请冲水']:
   items.append(dict(split='holdout-text',source=p.parent.name,text=text,category=c.get('category','未知'),confirmable=confirmation_supported(text,c.get('category','未知')),fresh_scoring=False))
# Include the storefront strings directly from OCR where prior semantic stage
# never ran. Unknown expectations are deliberate, not fabricated categories.
for scene,names in {'beijing':['LEGO','Tabi','BEAUTY&SALON'],'tianjin':['Roca']}.items():
 cached=json.loads((ROOT/f'runtime/refactor2/holdout-run/{scene}/ocr-cache.json').read_text());seen={o['text'] for f in cached for o in f['result']['texts']}
 for name in names:
  if name in seen:items.append(dict(split='holdout-text',source=scene,text=name,expected='玩具店' if name=='LEGO' else '美发店' if name=='BEAUTY&SALON' else '未知',expected_confirmation=False if name in ['LEGO','Tabi','Roca'] else True,fresh_scoring=False))
json.dump(dict(status='draft/offline only',baseline_commit='fcd6c8a',cached_frames=len(cache),tracks=len(tracker.export()),entity_links=sum(t.get('entity_id',t['track_id'])!=t['track_id'] for t in tracker.tracks.values()),coarse_after_entity_dedup=classify_count,holdout_text_cases=items,limitations=['No new model scoring offline: existing caches cannot verify independent binary logits.','Held-out text cases are regression coverage, not held-out video metrics.']), (folder/'offline.json').open('w'),ensure_ascii=False,indent=2)
print('cached frames',len(cache),'deduplicated coarse',classify_count,'heldout text cases',len(items))
