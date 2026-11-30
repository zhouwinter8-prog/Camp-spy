"""Reject serialized answers as identities and duplicated/disputed notifications."""
import json,sqlite3,sys,re
from pathlib import Path

def check(folder):
 db=sqlite3.connect(Path(folder)/'memory.sqlite');db.row_factory=sqlite3.Row
 entities=[dict(r) for r in db.execute('select * from entities')];alerts=[dict(r) for r in db.execute('select * from alerts')]
 invalid=[e for e in entities if re.search(r'[`{}\[\]]|bbox|text_content|箭头指向|有，|没有，',e['canonical_name'])]
 disputed=[a for a in alerts if any(e['id']==a['entity_id'] and e['status']=='disputed' for e in entities)]
 duplicate_tracks=[];seen={}
 for e in entities:
  for t in json.loads(e['track_ids']):
   if t in seen:duplicate_tracks.append([t,seen[t],e['id']])
   seen[t]=e['id']
 long=[a for a in alerts if len(json.loads(a['payload'])['text'])>12]
 result=dict(entities=len(entities),alerts=len(alerts),invalid_names=invalid,disputed_alerts=disputed,duplicate_tracks=duplicate_tracks,long_alerts=long,passes=not(invalid or disputed or duplicate_tracks or long))
 return result
if __name__=='__main__':
 r=check(sys.argv[1]);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(0 if r['passes'] else 1)
