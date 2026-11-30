import ast,json,re,statistics
from pathlib import Path
H=Path(__file__).parent;OLD=H.resolve().parents[2]/'live-pipeline'
# Import only scoring function ASTs, never execute historical report's file-writing body.
source=ast.parse((OLD/'eval/model_compare/report.py').read_text());ns=dict(json=json,re=re)
exec(compile(ast.Module(body=[n for n in source.body if isinstance(n,ast.FunctionDef) and n.name in ['obj','norm','lev','textocr','boxes','hit','yes']],type_ignores=[]),'scoring','exec'),ns)
m=json.loads((OLD/'eval/model_compare/manifest.json').read_text());rows=json.loads((H/'offline.json').read_text());lookup={r['id']:r for r in rows};scored=[]
for c in m['A']:
 a=lookup[c['id']+'-full']['result']['raw'];b=lookup[c['id']+'-crop']['result']['raw'];bs=ns['boxes'](a)
 scored.append(dict(section='A',id=c['id'],positive=c['positive'],localization=any(ns['hit'](v,c['target_box_960']) for v in bs) if c['positive'] else bool(bs),answer=ns['yes'](b),raw_full=a,raw_crop=b))
for c in m['B_crop']:
 raw=lookup[c['id']]['result']['raw'];pattern=r'[A-Za-z]' if 'LEGO' in c['reference_transcript'].upper() else r'[\u4e00-\u9fff]'
 ref=''.join(re.findall(pattern,ns['norm'](c['reference_transcript']))).lower();hyp=''.join(re.findall(pattern,ns['norm'](ns['textocr'](raw)))).lower()
 scored.append(dict(section='B_crop',id=c['id'],raw=raw,reference=ref,hypothesis=hyp,errors=ns['lev'](ref,hyp),characters=len(ref)))
for c in m['C']:
 result=lookup[c['id']]['result']['results'][0];scored.append(dict(section='C',id=c['id'],text=c['text'],expected=c['expected_category'],category=result['category'],correct=ns['norm'](result['category'])==ns['norm'](c['expected_category']),ambiguous=c['ambiguous']))
a=[r for r in scored if r['section']=='A'];b=[r for r in scored if r['section']=='B_crop'];c=[r for r in scored if r['section']=='C']
summary=dict(A_full_positive_hits=sum(r['localization'] for r in a if r['positive']),A_positive_count=sum(r['positive'] for r in a),A_negative_boxes=sum(r['localization'] for r in a if not r['positive']),A_crop_positive_yes=sum(r['answer']=='yes' for r in a if r['positive']),A_crop_negative_yes=sum(r['answer']=='yes' for r in a if not r['positive']),B_errors=sum(r['errors'] for r in b),B_characters=sum(r['characters'] for r in b),C_correct=sum(r['correct'] for r in c),C_count=len(c),C_clear_correct=sum(r['correct'] for r in c if not r['ambiguous']),C_clear_count=sum(not r['ambiguous'] for r in c))
summary['latencies']={sec:dict(count=len(v),median_wall_s=statistics.median(r['wall_s'] for r in v),median_gpu_s=statistics.median(r['result'].get('gpu_seconds',0) for r in v)) for sec in ['A1','A2','B_crop','B_full','C'] if (v:=[r for r in rows if r['section']==sec])}
(H/'offline-scored.json').write_text(json.dumps(scored,ensure_ascii=False,indent=2));(H/'offline-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
