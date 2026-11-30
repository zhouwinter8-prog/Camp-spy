import test from 'node:test';import assert from 'node:assert/strict';
import {createMemoryAgent}from './memory-agent.mjs';import{eventMention}from './event-memory.mjs';
import {matchingMemorySources}from './memory-citations.mjs';
function add(m,id,content,kind='event'){m.archive({id,conversation:id,role:'user',content,created_at:'2026-11-21T00:00:0'+id.length+'Z'});m.accept(id,[{evidence:content,kind}]);}
test('event grammar accepts explicit user progress and rejects questions, hypotheses and negated completion',()=>{
 assert.equal(eventMention('周五要汇报，有点紧张，但别一直催我。').stage,'planned');assert.equal(eventMention('汇报结束了。').stage,'completed');
 for(const text of ['汇报结束了吗？','如果我的汇报结束了','他明天要面试。','我还没完成汇报。','汇报不取消了。'])assert.equal(eventMention(text),null);
});
test('preparation and completion form one event with exact source provenance',()=>{
 const m=createMemoryAgent(':memory:');try{add(m,'a','周五要汇报，有点紧张，但别一直催我。');add(m,'bb','汇报结束了。');
 const events=m.events();assert.equal(events.length,1);assert.equal(events[0].stage,'completed');assert.equal(events[0].updates.length,2);
 const result=m.recall('汇报结束了');assert.ok(result.sources.some(s=>s.id==='a'));assert.match(result.prompt,/事件记忆/);assert.match(result.prompt,/别一直催我/);assert.ok(result.sources[0].event);
 }finally{m.close()}
});
test('several upcoming events are not silently joined by a vague completion',()=>{
 const m=createMemoryAgent(':memory:');try{add(m,'a','周五要汇报。');add(m,'bb','下周也要汇报。');add(m,'ccc','汇报结束了。');
 assert.equal(m.events().length,2);assert.ok(m.events().every(e=>e.stage==='planned'));assert.equal(m.recall('汇报结束了').eventMemory.ambiguous,true);
 }finally{m.close()}
});
test('on-mention permission gates lexical, semantic and prior dialogue paths',()=>{
 const m=createMemoryAgent(':memory:');try{const text='周五要汇报，有点紧张，但别一直催我。';add(m,'a',text);const event=m.events()[0];m.eventPolicy(event.id,'on_mention');
 assert.equal(m.recall('今天紧张',null,[{id:'a',similarity:1}]).sources.length,0);
 assert.ok(m.recall('我的汇报准备得怎么样').sources.length);assert.equal(m.canRecall('a','今天紧张'),false);
 assert.deepEqual(m.filterRows([{role:'user',content:text},{role:'assistant',content:'好，不催。'}],'今天紧张'),[]);
 assert.equal(m.filterRows([{role:'user',content:text},{role:'assistant',content:'好，不催。'}],'汇报结束了').length,2);
 }finally{m.close()}
});
test('never policy preserves user access while preventing recall and supports restoration',()=>{
 const m=createMemoryAgent(':memory:');try{add(m,'a','明天要面试，有点紧张。');const event=m.events()[0];m.eventPolicy(event.id,'never');
 assert.ok(m.source('a'));assert.equal(m.events().length,1);assert.equal(m.recall('面试',null,[{id:'a',similarity:1}]).sources.length,0);assert.equal(m.allowText('明天要面试，有点紧张。','面试'),false);
 m.eventPolicy(event.id,'natural');assert.ok(m.recall('面试').sources.length);assert.throws(()=>m.eventPolicy(event.id,'invalid'));
 }finally{m.close()}
});
test('pending high-priority goals wait for consent; assistant content does not create an event',()=>{
 const m=createMemoryAgent(':memory:');try{add(m,'a','我计划周五要汇报。','goal');assert.equal(m.events().length,0);m.confirm(m.proposals('a')[0].id,true);assert.equal(m.events().length,1);
 m.archive({id:'bot',conversation:'bot',role:'assistant',content:'面试结束了。'});m.accept('bot',[{kind:'event',evidence:'面试结束了。'}]);assert.equal(m.events().length,1);
 }finally{m.close()}
});
test('forgetting removes event provenance and deleting a conversation prunes empty event records',()=>{
 const m=createMemoryAgent(':memory:');try{add(m,'a','周五要汇报。');add(m,'bb','汇报结束了。');m.feedback('a','forget');assert.equal(m.events()[0].updates.length,1);assert.ok(!m.recall('汇报').prompt.includes('周五要汇报'));
 m.removeConversation('bb');assert.equal(m.events().length,0);
 }finally{m.close()}
});
test('short event details produce provenance only for a unique exact match with a backward reference',()=>{
 const source={id:'a',quote:'周五要汇报，有点紧张，但别一直催我。',event:{id:'event'}};
 assert.equal(matchingMemorySources('之前你说有点紧张，现在结束了。','汇报结束了',[source]).length,1);
 assert.equal(matchingMemorySources('有点紧张也没关系。','汇报结束了',[source]).length,0);
 assert.equal(matchingMemorySources('之前你说有点紧张。','汇报结束了',[source,{...source,id:'b'}]).length,0);
});
