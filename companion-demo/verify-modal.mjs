import{readFileSync}from'node:fs';import{randomUUID}from'node:crypto';import assert from'node:assert/strict';
const base=process.env.VERIFY_BASE||'http://127.0.0.1:8790',conversation=randomUUID();
async function turn(message,images){
 const r=await fetch(base+'/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({conversation,message,images,agent:'auto',mode:'listen',activity:'companion'})});
 const wire=await r.text();assert.ok(r.ok);assert.match(wire,/event: done/);assert.ok(!wire.includes('event: error'));
 const events=wire.split('\n\n').map(block=>{const name=block.match(/^event: (.+)/)?.[1],raw=block.match(/\ndata: (.+)/)?.[1];return raw?{name,data:JSON.parse(raw)}:null;}).filter(Boolean);
 return {text:events.filter(e=>e.name==='delta').map(e=>e.data.text).join(''),agent:events.find(e=>e.name==='agent')?.data};
}
try{
 const vision=await turn('请只说明这张测试图片的背景颜色和中间图形。',['data:image/png;base64,'+readFileSync('data/vision-fixture.png').toString('base64')]);
 assert.match(vision.text,/蓝/);assert.match(vision.text,/黄/);assert.match(vision.text,/圆/);
 const meeting=await turn('帮我整理会议纪要：以下是虚构材料，张同学负责明天完善原型，李同学周五测试，接口方案尚未确定。');assert.equal(meeting.agent.agent,'meeting');assert.match(meeting.text,/张|原型/);
 const rest=await turn('有点累，先别分析，陪我待一会儿。');assert.equal(rest.agent.agent,'companion');
 const business=await turn('请模拟业务接待，演练一下接待流程。');assert.equal(business.agent.agent,'business');assert.equal(business.agent.flow.step,0);
 const next=await turn('我需要做一个桌面陪伴机器人的小样。');assert.equal(next.agent.flow.step,1);
 console.log('PASS real vision via chat endpoint; on-demand meeting → companion; persistent intake steps');
}finally{const r=await fetch(base+'/api/history',{method:'DELETE',headers:{'Content-Type':'application/json'},body:JSON.stringify({conversation})});assert.ok(r.ok);}
