"""Read-only draft offline gate and annotated full original-frame receipts."""
import html,json,sys
from pathlib import Path
from PIL import Image,ImageDraw
from assistant.config import ROOT
from assistant.perception.tracking import iou

def evaluate(folder):
 folder=Path(folder);truth=json.loads((ROOT/'eval/truth/restore_ground.draft.json').read_text());rows=json.loads((folder/'results.json').read_text())
 hits=[];negative=[];lines=['| 源秒 | 触发 | 定位原文 | 候选框（原帧像素） | 核验原文 | 通过 | GPU 秒 |','|---:|---|---|---|---|---|---:|']
 for row in rows:
  r=row['result'];target=truth['target_boxes_960'].get(str(row['frame_id']))
  matched=[o for o in r['objects'] if target and iou([x/2 for x in o['box']],target)>=.1]
  if row['required_window'] and matched:
   hits.append(row['source_ts']);im=Image.open(row['original_path']).convert('RGB');draw=ImageDraw.Draw(im)
   draw.rectangle([x*2 for x in target],outline='lime',width=3)
   for o in matched:draw.rectangle(o['box'],outline='red',width=2)
   im.save(folder/f"accepted-{row['source_ts']:.1f}.jpg")
  if row['negative'] and r['objects']:negative.append(row['source_ts'])
  def esc(text):return html.escape(str(text)).replace('|','\\|').replace('\n','<br>')
  lines.append(f"| {row['source_ts']} | {row['triggered']} | {esc([c['response'] for c in r['calls'] if c['task']=='referring'])} | {esc([c['box'] for c in r['candidates']])} | {esc([c.get('raw') for c in r['candidates']])} | {bool(r['objects'])} | {r['gpu_seconds']:.4f} |")
 out=dict(status='draft',passed=bool(hits) and not negative and len(rows)==len(truth['samples']),target_hits=hits,negative_passes=negative,negative_frames=sum(r['negative'] for r in rows),frames=len(rows),gpu_seconds=sum(r['result']['gpu_seconds'] for r in rows))
 (folder/'gate.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');(folder/'answers.md').write_text('\n'.join(lines)+'\n');return out
if __name__=='__main__':print(json.dumps(evaluate(sys.argv[1]),ensure_ascii=False,indent=2))
