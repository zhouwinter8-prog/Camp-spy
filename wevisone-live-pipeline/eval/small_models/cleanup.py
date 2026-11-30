import pathlib,subprocess,json,time,datetime
P=pathlib.Path(__file__).parent
assert (P/'clip-simple-result-4.json').exists() and (P/'native-result-4.json').exists() and (P/'board-result-4.json').exists() and (P/'clip-exact-result-4.json').exists(),'Measurements not finished'
def call(args):
 p=subprocess.run(args,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE);return {'command':args,'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
containers=json.loads(subprocess.check_output(['modal','container','list','--json']));owned=[x for x in containers if x.get('app_name')=='irisview-small-models'];actions=[]
for row in owned:actions.append(call(['modal','container','stop','--yes',row['container_id']]))
apps=json.loads(subprocess.check_output(['modal','app','list','--json']));ownedapps=[x for x in apps if x.get('description')=='irisview-small-models']
for row in ownedapps:
 if row['state']!='stopped':actions.append(call(['modal','app','stop',row['app_id']]))
time.sleep(3)
remaining=[x for x in json.loads(subprocess.check_output(['modal','container','list','--json'])) if x.get('app_name')=='irisview-small-models']
volume=call(['modal','volume','delete','irisview-small-models-cache','--yes'])
status={'checked_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'remaining_task_containers':remaining,'volume_deleted':volume['returncode']==0,'volume_command':volume,'stop_actions':actions,'note':'仅清理本任务App/Volume，未处理其他App。'}
(P/'cleanup.json').write_text(json.dumps(status,ensure_ascii=False,indent=2));(P/'billing_after.json').write_bytes(subprocess.check_output(['modal','billing','report','--for','today','--json']));(P/'apps_after.json').write_text(json.dumps([x for x in json.loads(subprocess.check_output(['modal','app','list','--json'])) if x.get('description')=='irisview-small-models'],ensure_ascii=False,indent=2))
print(json.dumps(status,ensure_ascii=False));assert not remaining and status['volume_deleted'],'Cleanup incomplete'
