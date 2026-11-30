"""Evaluate the saved answers against the pre-inference draft, no cloud calls."""
import json,sys,html
from pathlib import Path
from assistant.config import ROOT

def evaluate(folder):
 folder=Path(folder)
 truth=json.loads((ROOT/'eval/truth/tile_verify.draft.json').read_text())
 batches=json.loads((folder/'results.json').read_text())
 answers={(r['case_id'],r['tile_index'],r['category']):r for b in batches for r in b['tile_results']}
 board_recall=0;negative_boards=[];negative_tiles=[];exit_mismatches=[];missing=[]
 lines=['# TILE-VERIFY-FIX 离线草稿真值评测','','| 图 | 块 | 任务 | 草稿 | 解析 | 方向 | 回答原文 | 分摊 GPU 秒 |','|---|---:|---|---|---|---|---|---:|']
 for case in truth['cases']:
  positive=False
  for tile in case['tiles']:
   for category,label in tile['draft_labels'].items():
    key=(case['id'],tile['index'],category);r=answers.get(key)
    if r is None:missing.append(key);continue
    yes=r['verdict']=='yes'
    if category=='厕所标识':
     positive|=yes
     if yes and not label:negative_tiles.append(key)
    elif r['verdict']!=('yes' if label else 'no'):exit_mismatches.append(key)
    raw=html.escape(r['raw']).replace('|','\\|').replace('\n','<br>')
    lines.append(f"| {case['id']} | {tile['index']} | {category} | {label} | {r['verdict']} | {r['direction']} | {raw} | {r['allocated_gpu_seconds']:.4f} |")
  if case['positive']:board_recall+=positive
  elif positive:negative_boards.append(case['id'])
 result=dict(status='draft',positive_board_recalled=board_recall,positive_board_total=sum(c['positive'] for c in truth['cases']),negative_board_false_positives=negative_boards,negative_tile_false_positives=negative_tiles,exit_tile_mismatches=exit_mismatches,missing=missing,gpu_seconds=sum(b['gpu_seconds'] for b in batches))
 result['passed']=board_recall>=3 and not (negative_boards or negative_tiles or exit_mismatches or missing)
 (folder/'gate.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
 lines+=['','```json',json.dumps(result,ensure_ascii=False,indent=2),'```','','单块耗时为共享批次时长按槽位均摊，非独立实测。真值为同一场景重复视图草稿，不作为留出集泛化证据。']
 (folder/'answers.md').write_text('\n'.join(lines)+'\n')
 return result

if __name__=='__main__':print(json.dumps(evaluate(sys.argv[1]),ensure_ascii=False,indent=2))
