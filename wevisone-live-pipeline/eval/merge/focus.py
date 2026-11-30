"""Requirement-derived brain checks, fresh data, never product language rules."""
import tempfile,json,time
from pathlib import Path
from assistant.agent.core import Agent
from assistant.agent import storage
from assistant.memory.store import UnifiedMemory

def run(brain):
    results=[]
    for name,text in [('discovery','帮我看看附近有没有卖奶茶的'),('complete','奶茶已经喝上了'),('forget_memory','把奈雪 的茶那条记录删了'),('cancel','算了'),('unseen_name','找吉野家吃饭')]:
        with tempfile.TemporaryDirectory() as d:
            m=UnifiedMemory(Path(d)/'m.sqlite','focus','2026-11-07');calls=[]
            def measured(ctx):
                value=brain(ctx);calls.append(dict(mode=ctx.get('mode'),raw=value['raw'],gpu_seconds=value.get('gpu_seconds')));return value
            a=Agent(m,measured)
            if name in ['complete','cancel']:a.add('奶茶店')
            if name=='forget_memory':
                m.set_profile('preference','茶饮')
                track=dict(track_id='focus-entity',t_first=1,t_last=2)
                entity=dict(canonical_name='奈雪 的茶',category='奶茶店',status='verified',confidence=.95,direction='前方',evidence={})
                m.record_understanding(track,dict(entity=entity),dict(frame_path='requirement-fixture.jpg',box=[10,10,100,100],source_ts=2))
            if name=='cancel':storage.put(m,'pending',dict(type='confirm',actions=[dict(action='clear_all',task_ids=[t['id'] for t in a.tasks()])],reply='确认操作'))
            t=time.time();reply=a.command(text);pending=storage.get(m,'pending');tasks=a.tasks();view=a.state['agent']
            ok = (bool(tasks) and '发现' not in reply and '看到吉野家' not in reply) if name=='discovery' else not tasks if name=='complete' else bool(pending and pending['type']=='confirm' and pending['actions'][0].get('scope')=='memory' and m.rows('SELECT * FROM profile')) if name=='forget_memory' else pending is None and len(tasks)==1 if name=='cancel' else len(tasks)==1 and json.loads(tasks[0]['rule']).get('canonical_contains')=='吉野家'
            results.append(dict(name=name,input=text,pass_effect=bool(ok),reply=reply,pending=pending,tasks=tasks,state=view,model_calls=calls,wall_s=time.time()-t));m.close()
    return results
