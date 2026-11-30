import test from'node:test';import assert from'node:assert/strict';import{createLatestRenderer}from'./public/ui-scheduler.js';
test('a burst of 1000 text deltas renders once; final flush cannot replay stale text',()=>{
 let next=0;const callbacks=new Map(),rendered=[];
 const view=createLatestRenderer(text=>rendered.push(text),{schedule:fn=>{callbacks.set(++next,fn);return next;},cancel:id=>callbacks.delete(id)});
 for(let i=0;i<1000;i++)view.push('累计回复'+i);assert.equal(callbacks.size,1);assert.equal(rendered.length,0);
 const first=[...callbacks.values()][0];callbacks.clear();first();assert.deepEqual(rendered,['累计回复999']);
 view.push('最后一句');view.flush();assert.equal(callbacks.size,0);assert.deepEqual(rendered,['累计回复999','最后一句']);view.flush();assert.equal(rendered.length,2);
 view.push('已取消');view.cancel();assert.equal(callbacks.size,0);view.flush();assert.equal(rendered.length,2);
});
