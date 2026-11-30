import pathlib,subprocess,time,json
P=pathlib.Path(__file__).parent;deadline=time.monotonic()+3600
while not (P/'server-result-4.json').exists():
 if time.monotonic()>deadline:raise TimeoutError('Waiting for main measurement')
 if 'Traceback' in (P/'continue.log').read_text():raise RuntimeError('Main controller failed')
 time.sleep(5)
for stage,cost_bound in [('clip2',.0265),('clip4',.0422)]:
 bill=json.loads(subprocess.check_output(['modal','billing','report','--for','today','--json']));cost=sum(float(x['cost']) for x in bill if x.get('description') in ['irisview-small-models','irisview-small-models-cache'])
 if cost+cost_bound+.03>.5:raise RuntimeError(f'Budget stop: {cost}')
 print('START',stage,'billed',cost,flush=True)
 with (P/f'stage-{stage}.log').open('w') as log:subprocess.run(['modal','run',str(P/'run.py'),'--stage',stage],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=700)
 print('DONE',stage,flush=True)
