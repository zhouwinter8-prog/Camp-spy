"""CPU-only audit; original databases opened read-only and backed up to temp files."""
import ast,datetime,hashlib,importlib.util,json,re,sqlite3,sys,tempfile,time
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from assistant.memory.store import UnifiedMemory
from assistant.intents.commands import command
from assistant.intents.matching import compile_intents
from assistant.decision.rules import TwoStage
PROTO=Path('/home/ubuntu/wevisone-modal/agent-v1')
spec=importlib.util.spec_from_file_location('proto_memory',PROTO/'memory.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
OUT={};tmp=tempfile.TemporaryDirectory();work=Path(tmp.name)
def record(k,**v): OUT[k]=v
def backup(src,dest):
 a=sqlite3.connect('file:'+str(src)+'?mode=ro',uri=True);b=sqlite3.connect(dest);a.backup(b);a.close();b.close()
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
sources={'main':Path('/home/ubuntu/wevisone-modal/live-pipeline/runtime/unify-a2/live/memory.sqlite'),'prototype':PROTO/'agent-v1-restroom-20261107-024351/users/demo-user/memory.sqlite'}
before={k:digest(p) for k,p in sources.items()}
inputs=['帮我留意厕所和奶茶店','我想喝奶茶','不要奶茶了，找咖啡','不对，是奶茶','先找厕所','只停咖啡','全部清空','刚才看到什么','刚才那家在哪','还有什么没办完','昨天想找的东西找到了吗','今天天气真好','找奶差','我腰不舒服','忘掉我想喝奶茶','删除刚才那条记忆','今天怎么样','取消全部任务']
for kind,src in sources.items():
 p=work/(kind+'.sqlite');backup(src,p)
 if kind=='main':
  m=UnifiedMemory(p,'audit','2026-11-07');state=SimpleNamespace(memory=m,lazy=None,state={})
  def run(text,n):return command(state,text)
  snapshot=lambda: {'tasks':m.rows('SELECT * FROM intents'),'profiles':m.rows('SELECT * FROM profile'),'history':m.rows('SELECT * FROM profile_history')}
 else:
  m=mod.Memory(p);m.session('audit','2026-11-07','audit')
  ns=dict(mem=m,sid='audit',re=re,blank=None,predict=lambda *a,**kw:'STUB: no model invoked')
  tree=ast.parse((PROTO/'infer.py').read_text());funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ['ingest','ask']]
  exec(compile(ast.Module(body=funcs,type_ignores=[]),str(PROTO/'infer.py'),'exec'),ns)
  def run(text,n):
   ns['ingest'](n,text)
   # ingest's question branch does not call ask: record its actual lack of response.
   return m.rows('dialogue','session=? AND ts=?',('audit',n))
  snapshot=lambda: {'tasks':m.rows('intents'),'profiles':m.rows('profiles'),'history':m.rows('profile_history')}
 record(kind+'.baseline',source=str(src),snapshot=snapshot())
 for n,text in enumerate(inputs):
  prior=snapshot();answer=run(text,n);record(kind+'.dialogue.'+str(n),input=text,output=answer,before=prior,after=snapshot())
 if kind=='main':
  for text in ['刚才看到什么','刚才那家在哪','昨天想找的东西找到了吗','今天怎么样','火星咖啡在哪']:
   c=compile_intents(text);record(kind+'.query.'+text,input=text,output=m.query(text,rule=c[0]['rule'] if c else None))
  m.set_profile('drink_wish','奶茶',at=100);m.set_profile('drink_wish','咖啡',at=200)
  record(kind+'.profile_history',old=m.profile_as_of('drink_wish',150),new=m.profile_as_of('drink_wish',250))
  c=compile_intents('找奶茶')[0];iid=m.add_intent(c,'AUDIT tea');intent=m.rows('SELECT * FROM intents WHERE id=?',(iid,))[0]
  entities=m.entities_as_of(time.time());entity=next((e for e in entities if e['category']=='奶茶店'),None)
  if entity:
   a=m.alert_once(intent,entity,33);b=m.alert_once(intent,entity,34);record(kind+'.alert_once',first=a,second=b,task=m.rows('SELECT * FROM intents WHERE id=?',(iid,)))
  cid=m.add_intent(compile_intents('找咖啡')[0],'AUDIT cancel');m.cancel(cid);record(kind+'.cancel_api',task=m.rows('SELECT * FROM intents WHERE id=?',(cid,)))
  m.create_episode();record(kind+'.summary_api',episodes=m.rows('SELECT * FROM episodes'))
  record(kind+'.api_inventory',methods=[x for x in dir(m) if not x.startswith('_')])
  m.close();m=UnifiedMemory(p,'audit-next','2026-11-08');record(kind+'.nextday',profile=m.query('昨天想喝什么'),memory=m.query('昨天看到什么'),pending=m.pending());m.close()
 else:
  for text in ['刚才看到什么','刚才那家在哪','昨天想找的东西找到了吗','今天怎么样','火星咖啡在哪']:
   record(kind+'.query.'+text,input=text,output=m.retrieve('audit',100,text))
  m.profile('audit',101,'drink_wish','奶茶','audit');m.session('audit-next','2026-11-08','recall_only');m.profile('audit-next',1,'drink_wish','咖啡','audit')
  m.intent('audit',102,'drink_tea','AUDIT tea');iid=m.rows('intents')[-1]['id'];entity=m.rows('entities')[0]['id'];m.fulfill('audit',103,iid,entity,'audit synthetic completion');record(kind+'.fulfill_api',task=m.rows('intents','id=?',(iid,)))
  m.intent('audit',104,'drink_tea','AUDIT cancel');iid=m.rows('intents')[-1]['id'];m.cancel('audit',105,iid);record(kind+'.cancel_api',task=m.rows('intents','id=?',(iid,)))
  record(kind+'.api_inventory',methods=[x for x in dir(m) if not x.startswith('_')]);m.close();m=mod.Memory(p)
  record(kind+'.nextday',profile=m.retrieve('audit-next',2,'昨天想喝什么'),memory=m.retrieve('audit-next',3,'昨天厕所在哪'),pending=m.retrieve('audit-next',4,'还有什么没办完'));m.close()
# Real reminder decision, synthetic verified perception; no GPU.
alerts=[];events=[];d=TwoStage(lambda *x:events.append(x),alerts.append)
track={'track_id':'audit','t_last':2,'views':[{'box':[10,10,100,100],'source_ts':2}]};c=compile_intents('找奶茶')[0];intent=dict(c,id=999)
classification=dict(category='奶茶店',text='奶茶',confidence=.99);entity=dict(category='奶茶店',canonical_name='奶茶',status='verified',confidence=.99)
d.hint(track,classification,[intent]);d.resolve(track,entity,[intent]);d.hint(track,classification,[intent]);d.resolve(track,entity,[intent]);record('main.decision_task',alerts=alerts,events=events)
alerts=[];d=TwoStage(lambda *x:None,alerts.append);d.hint(track,classification,[]);d.resolve(track,entity,[]);record('main.decision_profile_only',input='profile exists but no task supplied',alerts=alerts)
# Extract the exact prototype proactive loop; supplied perception is an explicit stub.
tree=ast.parse((PROTO/'infer.py').read_text());loop=next(n for n in ast.walk(tree) if isinstance(n,ast.For) and isinstance(n.iter,ast.Call) and ast.unparse(n.iter)=='''mem.rows('intents', "status='pending'")''')
p=work/'proactive.sqlite';backup(sources['prototype'],p);m=mod.Memory(p);sid=m.rows('sessions')[0]['id'];m.intent(sid,0,'drink_tea','AUDIT reminder');eid=next(e['id'] for e in m.rows('entities') if e['identity_id'])
ns=dict(mem=m,sid=sid,ts=10,cat='tea',eid=eid,notified={},gb=[0,0,100,100],w=1920,canonical='AUDIT茶店',frame='stub.jpg',vcrop='stub-crop.jpg',reminders=[])
code=compile(ast.Module(body=[loop],type_ignores=[]),'prototype:exact-proactive-loop','exec')
for ts in [10,11,41]:ns['ts']=ts;exec(code,ns)
record('prototype.proactive_task',reminders=ns['reminders'],note='same identity at seconds 10,11,41; original loop extracted via AST')
m.db.execute("UPDATE intents SET status='cancelled'");m.db.commit();m.profile(sid,50,'drink_wish','奶茶','audit');ns['ts']=51;ns['reminders']=[];exec(code,ns);record('prototype.proactive_profile_only',reminders=ns['reminders']);m.close()
record('source_integrity',before=before,after={k:digest(p) for k,p in sources.items()},sqlite_copy='SQLite online backup to temporary directory; removed on exit',gpu_calls=0)
(ROOT/'eval/agent_audit/results.json').write_text(json.dumps(OUT,ensure_ascii=False,indent=2));print('wrote',len(OUT),'evidence entries');tmp.cleanup()
