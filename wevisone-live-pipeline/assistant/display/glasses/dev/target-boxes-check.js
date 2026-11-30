'use strict';
const assert=require('node:assert/strict');
const render=require('./video_hud').createRenderer();
const state={source_ts:5,coordinate_space:'hud',agent:{mode:'vision'},highlights:[
  {box:[120,100,150,80],track_id:'target',source_ts:5,stage:'confirm',label:'青禾饭庄'},
]};
const found=render({t:5,state});
assert.deepEqual(found.ids,['target']);
for (const [x,y,w,h] of [[120,100,150,3],[120,100,3,80],[120,177,150,3],[267,100,3,80]])
  assert.ok(found.rects.some(r=>r.x===x && r.y===y && r.w===w && r.h===h),'closed edge on video');
assert.ok(found.texts.some(r=>r.text==='青禾饭庄'));
assert.ok(found.widgets<=64);
const candidate=render({t:5,state:{...state,highlights:[{...state.highlights[0],stage:'hint'}]}});
assert.deepEqual(candidate.ids,['target']);
assert.ok(!candidate.rects.some(r=>r.x===120 && r.y===100 && r.w===150 && r.h===3));
const stale=render({t:6,state:{...state,source_ts:6}});
assert.deepEqual(stale.ids,[],'old-frame coordinates must not be painted');
console.log('PASS: confirmed rectangle and candidate corners overlay video; old boxes hidden; widget budget preserved');
