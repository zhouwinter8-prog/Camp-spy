import subprocess,pathlib,json,time
P=pathlib.Path(__file__).parent
for stage,maximum in [('class2',.0265),('4',.1266),('server2',.0793),('server4',.1266)]:
 bill=json.loads(subprocess.check_output(['modal','billing','report','--for','today','--json']))
 cost=sum(float(x['cost']) for x in bill if x.get('description')=='irisview-small-models')
 (P/'billing_progress.json').write_text(json.dumps(bill,indent=2))
 if cost+maximum+.03>.5:raise RuntimeError(f'Budget stop before {stage}: billed={cost}, next_bound={maximum}')
 print('START',stage,'billed',cost,flush=True)
 with (P/f'stage-{stage}.log').open('w') as log:subprocess.run(['modal','run',str(P/'run.py'),'--stage',stage],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=1900 if stage!='class2' else 700)
 print('DONE',stage,flush=True)
