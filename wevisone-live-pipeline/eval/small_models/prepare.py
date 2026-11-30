import sqlite3,json,pathlib
out=pathlib.Path(__file__).parent
c=sqlite3.connect('file:/home/ubuntu/wevisone-modal/live-pipeline/runtime/unify-a2/live/memory.sqlite?mode=ro',uri=True)
events=c.execute("select id,payload from events where type='understanding_recorded' order by id").fetchall();understandings=[json.loads(x[0]) for x in c.execute('select payload from understandings order by id')];labels=json.loads((out/'labels.json').read_text());a=[]
assert len(events)==len(understandings)
for (id,p),u in zip(events,understandings):
 p=json.loads(p);e=p.get('evidence',{});assert u['result']['track_id']==p['track_id'];assert u['result']['entity']['evidence']['ocr_labels']==e['ocr_labels'];v=u['view'];label=labels[str(id)]
 a.append(dict(id=id,track_id=p['track_id'],text=' '.join(e.get('ocr_labels',[])),view=[v['source_ts'],json.dumps(v['box']),v['frame_path']],view_method='exact understandings.payload.view, matched chronological track_id+ocr_labels',evidence=e,human_label=label['category'],label_note=label['note']))
(out/'a2.json').write_text(json.dumps(a,ensure_ascii=False,indent=2));(out/'taxonomy.json').write_text(pathlib.Path('assistant/understanding/taxonomy.json').read_text());g=json.load(open('/home/ubuntu/wevisone-modal/live-pipeline/eval/truth/ground_truth.draft.json'));(out/'truth.json').write_text(json.dumps(g,ensure_ascii=False));print('prepared',len(a),'exact corresponding views')
