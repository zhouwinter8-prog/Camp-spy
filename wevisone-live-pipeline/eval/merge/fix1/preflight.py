"""Capacity estimate from real fixed-engine measurements and complete offline arrivals."""
import json,statistics
from pathlib import Path
from assistant.config import CONFIG
H=Path(__file__).parent;R=H.parents[2]
m=json.loads((H/'measure.json').read_text());w=json.loads((H/'workload80.json').read_text());old=json.loads((R/'eval/merge/offline.json').read_text())
read=[c['gpu_seconds'] for r in m['reads'] for c in r['result']['calls'] if c['task']=='visual_transcription']
board=[r['result'].get('wall_seconds',r['result']['gpu_seconds']) for r in old if r['section']=='A2']
class_unit=sum(c['wall_seconds'] for c in m['classification']['calls'])/len(m['classification']['calls'])
split=dict(precise=statistics.median(read)*w['precision_tracks'],classification=class_unit*(len(w['texts'])+w['precision_tracks']),board=statistics.mean(board)*w['candidate_board_regions'],visual_scout=CONFIG['icons']['window_s']*CONFIG['icons']['gpu_fraction'],dialogue=2.5,dispatch=.05*(w['precision_tracks']+w['candidate_board_regions']+(len(w['texts'])+3)//4+14))
total=sum(split.values())*CONFIG['budget']['preflight_margin'];cpu=statistics.median(c['wall_s']/len(c['results']) for c in m['cpu'])
for scale in [1,1.5]:
 threshold=min(CONFIG['budget']['gpu_limit_s'],40*scale*.9)
 result=dict(passes=total<threshold and cpu<.5*scale,estimated_gpu_seconds=total,threshold=threshold,scale=scale,split=split,cpu_scan_median_s=cpu,input_interval_s=.5*scale,cpu_passes=cpu<.5*scale,gpu_passes=total<threshold,uncertainty_multiplier=1.2,inputs=['measure.json','workload80.json','../offline.json'],assumptions=['Complete 80-frame saved 1920 OCR arrivals use current tracking/admission; no CPU-drop reduction.','Measured true batch-of-four classification per-item wall cost extrapolated to 69 texts plus 7 readbacks; live batch occupancy can differ.','Precise median of four fixed-prompt measurements; current board prompt unchanged, all 19 admitted regions charged with mean of every historical positive/negative A2 crop.','Scout budget 8 GPU seconds over 40 seconds, shared charges also reduce scouts; 20% uncertainty includes estimation overrun.','2.5 seconds dialogue reservation and 50ms per dispatch allowance.','CPU is median RPC wall seconds per frame across 3 real pairs; cold first pair retained.'])
 (H/f'preflight-{scale}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(scale,result['passes'],total,cpu,split)
