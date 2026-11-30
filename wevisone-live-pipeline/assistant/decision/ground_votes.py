"""Two distinct verified frames per physical board or nearby target."""
import math
from assistant.config import CONFIG
from assistant.perception.tracking import iou
class GroundVotes:
    def __init__(self):self.records=[]
    def accept(self,category,frame_id,source_ts,box,board_ids=()):
        center=lambda b:((b[0]+b[2])/2,(b[1]+b[3])/2)
        record=next((r for r in reversed(self.records) if r['category']==category and 0<=source_ts-r['source_ts']<=CONFIG['perception']['track_max_gap_s'] and (set(board_ids)&set(r['board_ids']) or iou(box,r['box'])>.05 or math.dist(center(box),center(r['box']))<=max(box[2]-box[0],box[3]-box[1],r['box'][2]-r['box'][0],r['box'][3]-r['box'][1])*2)),None)
        if record is None:
            record=dict(entity_id='ground:'+str(len(self.records)+1),category=category,frames=[],board_ids=[]);self.records.append(record)
        if frame_id not in record['frames']:record['frames'].append(frame_id)
        record.update(source_ts=source_ts,box=list(box),board_ids=list(set(record['board_ids'])|set(board_ids)))
        return dict(record,confirmed=len(record['frames'])>=2)
