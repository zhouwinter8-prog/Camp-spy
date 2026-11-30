"""Self-contained visualization of real cached frames/HUD acknowledgments; no inference."""
import argparse,base64,json
from pathlib import Path

def build(folder,out):
    data=json.loads((folder/'evaluation-export.json').read_text())
    frames=json.loads((folder/'ocr-cache.json').read_text())
    payload=dict(frames=[dict(ts=f['source_ts'],image='data:image/jpeg;base64,'+base64.b64encode(Path(f['frame_path']).read_bytes()).decode()) for f in frames],
                 tracks=data['tracks'],alerts=[a for a in data['alerts'] if a.get('hud_source_ts') is not None])
    script=r'''
const d=DATA, c=document.querySelector('canvas'), x=c.getContext('2d'), slider=document.querySelector('input');
const imgs=d.frames.map(f=>{let i=new Image();i.src=f.image;return i});
let running=false, origin=0, source=0;
function draw(t){
 source=t;slider.value=t;let i=d.frames.findLastIndex(f=>f.ts<=t);if(i<0)i=0;
 x.clearRect(0,0,960,600);x.drawImage(imgs[i],0,50,960,540);
 const records=new Map();for(const a of d.alerts)if(a.hud_source_ts<=t)records.set(a.hint_key,a);
 let count=0;
 for(const a of records.values()){
  if(!['hint','confirm'].includes(a.stage))continue;
  const original=d.tracks.find(z=>(a.track_ids||[]).includes(z.track_id));if(!original)continue;
  const entity=original.entity_id||original.track_id;
  const candidates=d.tracks.filter(z=>(z.entity_id||z.track_id)===entity).flatMap(z=>z.views.filter(v=>v.source_ts<=t&&t-v.source_ts<=1.5));
  candidates.sort((a,b)=>b.source_ts-a.source_ts);const v=candidates[0];if(!v||count++>=3)continue;
  const b=v.box;x.strokeStyle=a.stage==='confirm'?'#36ef69':'#ffd34b';x.lineWidth=3;x.strokeRect(b[0],b[1]+50,b[2]-b[0],b[3]-b[1]);
  x.font='18px sans-serif';x.fillStyle=x.strokeStyle;x.fillText((a.stage==='confirm'?'确认 ':'提示 ')+a.canonical_name,b[0],Math.max(68,b[1]+45));
 }
 x.fillStyle='#111';x.fillRect(0,0,960,45);x.fillStyle='white';x.font='19px sans-serif';
 const done=new Set(d.alerts.filter(a=>a.stage==='confirm'&&a.hud_source_ts<=t).map(a=>a.intent));
 x.fillText(`源 ${t.toFixed(1)}s / 墙钟 ${(t*1.5).toFixed(1)}s　吉野家${done.has(1)?'✓':'寻找中'}　奶茶${done.has(2)?'✓':'寻找中'}　厕所${done.has(3)?'✓':'寻找中'}`,12,29);
}
function tick(now){if(!running)return;const t=(now-origin)/1500;if(t>39.5){running=false;draw(39.5);return}draw(t);requestAnimationFrame(tick)}
document.querySelector('button').onclick=()=>{running=!running;if(running){origin=performance.now()-source*1500;requestAnimationFrame(tick)}};
slider.oninput=()=>{running=false;draw(Number(slider.value))};imgs[0].onload=()=>draw(0);
'''.replace('DATA',json.dumps(payload,ensure_ascii=False).replace('<','\\u003c'),1)
    out.write_text('<!doctype html><meta charset="utf-8"><title>本轮真实推理缓存回放</title><style>body{background:#151515;color:#eee;font:16px sans-serif;max-width:1000px;margin:20px auto}canvas{width:100%;background:#111}input{width:80%}button{padding:10px}</style><h2>真实在线推理的缓存可视化回放</h2><p>非原生录屏。输入帧和提醒时间来自本轮实跑，无重新推理；本轮原始桌面录屏被其他窗口覆盖。</p><canvas width="960" height="600"></canvas><p><button>播放 / 暂停</button> <input type="range" min="0" max="39.5" step="0.1" value="0"></p><script>'+script+'</script>')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);p.add_argument('out',type=Path);a=p.parse_args();build(a.run,a.out)
