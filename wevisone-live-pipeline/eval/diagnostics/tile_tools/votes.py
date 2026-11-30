"""Bounded, per-physical-board/per-task attempts with two distinct frame votes."""
from assistant.config import CONFIG
from assistant.perception.tracking import area
class TileVotes:
    def __init__(self):self.records={}
    def key(self,board_id,task_id):return str(board_id)+'#task:'+str(task_id)
    def record(self,board_id,task_id):
        return self.records.setdefault(self.key(board_id,task_id),dict(attempts=0,inflight=False,frames=[],last=None,verdict=None))
    def eligible(self,board_id,task_id,view):
        r=self.record(board_id,task_id);cfg=CONFIG['tiles']
        if r['inflight'] or r['attempts']>=cfg['max_attempts'] or len(r['frames'])>=2:return False
        old=r['last']
        if old is None:return True
        if view['frame_id']==old['frame_id']:return False
        if r['verdict']=='yes':return True
        ratio=cfg['negative_upgrade_ratio'] if r['verdict']=='no' else cfg['unclear_upgrade_ratio']
        return area(view['box'])>=area(old['box'])*ratio or view.get('sharpness',0)>=max(1,old.get('sharpness',0))*ratio
    def start(self,board_id,task_id,view):
        r=self.record(board_id,task_id)
        if not self.eligible(board_id,task_id,view):return False
        r.update(attempts=r['attempts']+1,inflight=True,last=dict(view));return True
    def accept(self,board_id,task_id,view,answers):
        r=self.record(board_id,task_id);yes=[a for a in answers if a['verdict']=='yes']
        verdict='yes' if yes else 'invalid' if any(a['verdict']=='invalid' for a in answers) else 'unclear' if any(a['verdict']=='unclear' for a in answers) else 'no'
        if yes and view['frame_id'] not in r['frames']:r['frames'].append(view['frame_id'])
        r.update(inflight=False,verdict=verdict)
        return dict(verdict=verdict,confirmed=len(r['frames'])>=2,positive_frames=list(r['frames']),positive_tiles=yes,attempts=r['attempts'])
