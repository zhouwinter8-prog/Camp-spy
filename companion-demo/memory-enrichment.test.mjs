import test from 'node:test';
import assert from 'node:assert/strict';
import {explicitEntities,preferenceSignals,enrichMemoryRows} from './memory-enrichment.mjs';
import {createMemoryAgent} from './memory-agent.mjs';

test('explicit entity cues preserve names and avoid resolving pronouns',()=>{
 assert.deepEqual(explicitEntities('同事小林今天负责项目“星河”。'),[{kind:'person',name:'小林'},{kind:'project',name:'星河'}]);
 assert.deepEqual(explicitEntities('他今天也很忙。'),[]);
 const rows=[{id:'1',content:'同事小林今天负责汇报',score:.5,atoms:[]},{id:'2',content:'同事小李今天负责汇报',score:.5,atoms:[]}];
 const result=enrichMemoryRows('小林的汇报怎么样',rows);assert.equal(result[0].id,'1');assert.equal(result[0].entities[0].name,'小林');assert.deepEqual(result[1].entities,[]);
});
test('only confirmed first-person preferences form a timeline; hypotheses and other people stay separate',()=>{
 const row=evidence=>({atoms:[{state:'confirmed',kind:'preference',evidence}]});
 assert.equal(preferenceSignals(row('我现在不喜欢听雨声。'))[0].positive,false);
 assert.equal(preferenceSignals(row('我以前喜欢雨声。'))[0].historical,true);
 for(const evidence of ['小林喜欢雨声。','现在不喜欢雨声。','我可能喜欢雨声。','我喜欢雨声吗？'])assert.deepEqual(preferenceSignals(row(evidence)),[]);
 assert.deepEqual(preferenceSignals({atoms:[{state:'candidate',kind:'preference',evidence:'我喜欢雨声'}]}),[]);
});
function add(m,id,content,date,kind='preference',confirmed=true){
 m.archive({id,conversation:id,role:'user',content,created_at:date});m.accept(id,[{kind,evidence:content}]);
 const proposal=m.proposals(id)[0];if(proposal&&confirmed)m.confirm(proposal.id,true);
}
test('current preference ranks newer confirmed changes and keeps old statements retrievable as history',()=>{
 const m=createMemoryAgent(':memory:');try{
 add(m,'old','我喜欢听雨声。','2026-10-01T00:00:00Z');add(m,'new','我现在不喜欢听雨声。','2026-11-20T00:00:00Z','correction');
 const current=m.recall('我现在还喜欢雨声吗');assert.equal(current.sources[0].id,'new');
 const old=current.sources.find(s=>s.id==='old');assert.equal(old.preferenceChanges[0].newerSource,'new');assert.ok(m.source('old'));
 const past=m.recall('我以前喜欢雨声吗');assert.equal(past.sources[0].id,'old');assert.match(past.prompt,/旧原话保留为历史/);
 }finally{m.close()}
});
test('pending corrections, assistant statements and deleted sources cannot enter the enrichment path',()=>{
 const m=createMemoryAgent(':memory:');try{
 add(m,'old','我喜欢雨声。','2026-10-01T00:00:00Z');
 add(m,'pending','我现在不喜欢雨声。','2026-11-20T00:00:00Z','correction',false);
 m.archive({id:'assistant',conversation:'a',role:'assistant',content:'你现在不喜欢雨声。'});
 let r=m.recall('现在喜欢雨声吗',null,[{id:'pending',similarity:1},{id:'assistant',similarity:1}]);
 assert.deepEqual(r.sources.map(s=>s.id),['old']);assert.deepEqual(r.sources[0].preferenceChanges,[]);
 m.feedback('old','forget');assert.equal(m.recall('雨声',null,[{id:'old',similarity:1}]).sources.length,0);
 }finally{m.close()}
});
test('unknown timestamps and exact-object mismatches do not create false preference changes',()=>{
 const row=(id,text,date,time_known=1)=>({id,content:text,created_at:date,time_known,score:.5,atoms:[{state:'confirmed',kind:'preference',evidence:text}],retrieval:'关键词'});
 const rows=[row('a','我喜欢雨声。','2026-10-01T00:00:00Z',0),row('b','我不喜欢雨声。','2026-11-20T00:00:00Z'),row('c','我喜欢海浪。','2026-10-01T00:00:00Z')];
 const result=enrichMemoryRows('现在喜欢什么',rows);assert.ok(result.every(r=>r.preferenceChanges.length===0));
});
test('entity metadata disappears immediately after source suppression',()=>{
 const m=createMemoryAgent(':memory:');try{
 add(m,'person','同事小林今天负责项目“星河”。','2026-11-20T00:00:00Z','event');
 assert.equal(m.recall('小林的项目').sources[0].entities[0].name,'小林');
 m.feedback('person','wrong');assert.equal(m.recall('小林的项目').sources.length,0);
 assert.equal(m.status().enhancement.mem0Installed,false);
 }finally{m.close()}
});
