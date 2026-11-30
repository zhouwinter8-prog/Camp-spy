import test from 'node:test';
import assert from 'node:assert/strict';
import {extractRelationships,buildRelationshipGraph,relationshipLookup} from './relationship-memory.mjs';
import {createMemoryAgent} from './memory-agent.mjs';
import {planResponse,responseStrategyPrompt} from './response-strategy.mjs';

function add(m,id,text,{confirm=true,kind='relationship',date='2026-11-20T00:00:00Z'}={}){
 m.archive({id,conversation:id,role:'user',content:text,created_at:date});m.accept(id,[{kind,evidence:text}]);
 const p=m.proposals(id)[0];if(p&&confirm)m.confirm(p.id,true);
}
test('explicit relationship grammar captures people, roles, participation and responsibility',()=>{
 assert.equal(extractRelationships('小林是我的同事。')[0].subject.name,'小林');
 assert.equal(extractRelationships('我的朋友叫小林。')[0].subject.scope,'朋友');
 assert.equal(extractRelationships('小林和我一起做星河项目。').length,2);
 assert.equal(extractRelationships('王姐是星河项目的负责人。')[0].predicate,'负责');
 assert.equal(extractRelationships('星河项目负责人是王姐。')[0].subject.name,'王姐');
 assert.equal(extractRelationships('小林现在不是我的同事。')[0].negated,true);
 assert.equal(extractRelationships('小林是我的前同事。')[0].historical,true);
 for(const text of ['小林是我同事吗？','如果小林是我同事','小林可能是我的同事','故事里小林是我的同事','小林和王姐昨天聊天了。'])assert.deepEqual(extractRelationships(text),[]);
});
test('relationship facts await consent and rejected proposals do not enter the graph',()=>{
 const m=createMemoryAgent(':memory:');try{
 add(m,'pending','小林是我的同事。',{confirm:false});assert.equal(m.relationships('小林').edges.length,0);assert.equal(m.source('pending'),null);
 m.confirm(m.proposals('pending')[0].id,true);assert.equal(m.relationships('小林').edges.length,1);
 add(m,'declined','小李是我的朋友。',{confirm:false});m.confirm(m.proposals('declined')[0].id,false);assert.equal(m.relationships('小李').edges.length,0);
 }finally{m.close()}
});
test('two-hop retrieval connects a person to project responsibility and related event sources',()=>{
 const m=createMemoryAgent(':memory:');try{
 add(m,'person','小林是我的同事。');add(m,'project','小林和我一起做星河项目。');add(m,'owner','王姐是星河项目的负责人。');
 add(m,'event','星河项目昨天延期了。',{kind:'event'});
 const result=m.recall('小林最近怎么样');
 assert.ok(result.sources.some(s=>s.id==='owner'));assert.ok(result.sources.some(s=>s.id==='event'));
 assert.ok(result.relationships.edges.some(e=>e.source==='owner'));assert.match(result.prompt,/连接路径仅用来找相关原话/);
 assert.ok(result.relationships.edges.every(e=>result.sources.some(s=>s.id===e.source)));
 }finally{m.close()}
});
test('shared role labels and the user node never connect unrelated friends or projects',()=>{
 const facts=['小林是我的朋友。','小李是我的朋友。','小林和我一起做星河项目。','小李和我一起做海风项目。'].map((evidence,i)=>({source:String(i),evidence}));
 const result=relationshipLookup(buildRelationshipGraph(facts),'小林');
 assert.ok(!result.nodes.some(n=>n.name==='小李'));assert.ok(!result.nodes.some(n=>n.name==='海风项目'));
});
test('same-name roles remain ambiguous and pronouns use only the last user turn',()=>{
 const graph=buildRelationshipGraph([{source:'a',evidence:'小林是我的同事。'},{source:'b',evidence:'小林是我的朋友。'}]);
 const named=relationshipLookup(graph,'小林没回消息');assert.equal(named.needsClarification,true);assert.equal(named.nodes.filter(n=>n.name==='小林').length,2);
 const pronoun=relationshipLookup(graph,'他今天没回消息',{history:[{role:'user',content:'今天见了小林。'}]});assert.equal(pronoun.needsClarification,true);assert.ok(pronoun.pronounCandidates.length>0);
 const absent=relationshipLookup(graph,'他今天没回消息',{history:[{role:'assistant',content:'小林是不是很忙？'}]});assert.equal(absent.edges.length,0);assert.equal(absent.needsClarification,true);assert.deepEqual(absent.pronounCandidates,[]);
 assert.equal(relationshipLookup(graph,'其他工作都做完了',{history:[{role:'user',content:'今天见了小林。'}]}).edges.length,0);
});
test('relationship changes preserve old statements without claiming they are still current',()=>{
 const m=createMemoryAgent(':memory:');try{
 add(m,'old','小林是我的同事。',{date:'2026-10-01T00:00:00Z'});add(m,'new','小林现在不是我的同事。');
 const edges=m.relationships('小林').edges;assert.equal(edges.length,2);
 assert.deepEqual(edges.find(e=>e.source==='old').newerSources,['new']);assert.equal(edges.find(e=>e.source==='new').negated,true);
 assert.ok(m.source('old'));
 }finally{m.close()}
});
test('forgetting and source review invalidate cached relationships and prevent graph recall',()=>{
 const m=createMemoryAgent(':memory:');try{
 add(m,'a','小林是我的同事。');assert.ok(m.relationships('小林').edges.length);
 m.feedback('a','forget');assert.equal(m.relationships('小林').edges.length,0);assert.equal(m.recall('小林').sources.length,0);
 add(m,'b','小李是我的朋友。');assert.ok(m.relationships('小李').edges.length);
 const atom=m.search('小李')[0].atoms[0];m.review(atom.id,'rejected');assert.equal(m.relationships('小李').edges.length,0);
 }finally{m.close()}
});
test('same-name ambiguity permits one clarification but respects silence and refusal to answer',()=>{
 const p=planResponse({message:'他怎么了',relationshipAmbiguity:true});assert.equal(p.questionBudget,1);assert.equal(p.identityUncertain,true);assert.match(responseStrategyPrompt(p),/确认指代/);
 const q=planResponse({message:'别问了，先听我说',relationshipAmbiguity:true});assert.equal(q.questionBudget,0);assert.match(responseStrategyPrompt(q),/不擅自把代词替换/);
 assert.equal(planResponse({message:'安静陪我',relationshipAmbiguity:true}).identityUncertain,false);
});
