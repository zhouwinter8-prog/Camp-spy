import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createMemoryAgent, memoryScore } from './memory-agent.mjs';
import { MemoryCitationDecoder, matchingMemorySources } from './memory-citations.mjs';
import {memoryValue} from './memory-value.mjs';

test('lightweight admission preserves originals but excludes one-off preferences from lexical and semantic recall',()=>{
 const m=createMemoryAgent(':memory:');try{
  const quote='我今天喝了咖啡。';m.archive({id:'oneoff',conversation:'x',role:'user',content:quote});
  m.accept('oneoff',[{kind:'preference',evidence:quote,lifetime:'temporary',value:'archive'}]);
  assert.equal(m.status().archive,1);assert.equal(m.proposals('x').length,0);
  assert.equal(m.search('咖啡')[0].content,quote);assert.equal(m.source('oneoff'),null);
  assert.equal(m.recall('咖啡',null,[{id:'oneoff',similarity:.99}]).sources.length,0);
 }finally{m.close();}
});
test('recurring coping statements retain exact context and still require confirmation',()=>{
 const m=createMemoryAgent(':memory:');try{
  const quote='我压力大时会独自去便利店买咖啡，让自己暂时离开办公室。';
  m.archive({id:'coping',conversation:'x',role:'user',content:quote});
  m.accept('coping',[{kind:'preference',evidence:quote,lifetime:'temporary',value:'archive'}]);
  const p=m.proposals('x')[0];assert.ok(p);assert.equal(p.evidence,quote);assert.equal(m.source('coping'),null);
  m.confirm(p.id,true);assert.ok(m.recall('办公室咖啡').sources.some(s=>s.quote===quote));
 }finally{m.close();}
});
test('grounded date-inclusive expiry blocks lexical/vector/confirmation while preserving archive',()=>{
 let clock=Date.parse('2026-11-23T00:00:00Z');const m=createMemoryAgent(':memory:',{now:()=>clock});try{
  const quote='我计划到2026-11-24准备项目汇报。';
  m.archive({id:'deadline',conversation:'x',role:'user',content:quote});m.accept('deadline',[{kind:'goal',evidence:quote,lifetime:'phase'}]);
  const p=m.proposals('x')[0];assert.ok(p);m.confirm(p.id,true);assert.ok(m.source('deadline'));
  clock=Date.parse('2026-11-25T00:00:00Z');assert.equal(m.source('deadline'),null);
  assert.equal(m.recall('项目汇报',null,[{id:'deadline',similarity:.99}]).sources.length,0);
  assert.equal(m.search('项目')[0].content,quote);
  m.archive({id:'late',conversation:'x',role:'user',content:quote+'现在还没确认'});m.accept('late',[{kind:'goal',evidence:quote+'现在还没确认',lifetime:'phase'}]);
  assert.equal(m.proposals('x').length,0);
 }finally{m.close();}
});
test('unknown duration and ungrounded model dates never silently expire a memory',()=>{
 assert.equal(memoryValue({evidence:'我喜欢雨声。',kind:'preference',lifetime:'unknown',expiresAt:'2026-01-01'}).expiresAt,null);
 assert.equal(memoryValue({evidence:'我计划2026-12-01出发。',kind:'goal',lifetime:'phase'}).expiresAt,null);
 assert.equal(memoryValue({evidence:'我计划到2026-02-30做完。',kind:'goal',lifetime:'phase'}).expiresAt,null);
 assert.equal(memoryValue({evidence:'请记住我今天喝了咖啡。',kind:'preference',lifetime:'temporary',value:'archive'}).archiveOnly,false);
 assert.equal(memoryValue({evidence:'今天喝了咖啡。',kind:'preference',lifetime:'temporary'},{context:'请记住，今天喝了咖啡。'}).archiveOnly,false);
 assert.equal(memoryValue({evidence:'我今天买了房。',kind:'event'}).archiveOnly,false);
});
test('memory admission persists on restart without altering legacy confirmed facts',()=>{
 const dir=mkdtempSync(join(tmpdir(),'memory-value-'));const path=join(dir,'db.sqlite');let m=createMemoryAgent(path);
 try{
  m.archive({id:'legacy',conversation:'x',role:'user',content:'我喜欢雨声。'});m.accept('legacy',[{evidence:'我喜欢雨声。',kind:'preference'}]);m.confirm(m.proposals('x')[0].id,true);
  m.archive({id:'temp',conversation:'x',role:'user',content:'我今天喝了茶。'});m.accept('temp',[{evidence:'我今天喝了茶。',kind:'preference'}]);
  m.close();m=createMemoryAgent(path);assert.ok(m.source('legacy'));assert.equal(m.source('temp'),null);assert.equal(m.status().archive,2);
 }finally{m.close();rmSync(dir,{recursive:true,force:true});}
});

test('citation markers survive every streaming boundary without reaching spoken or displayed text', () => {
  const input = '之前你说过喜欢雨声。[[memory:R1]]要不要放一点？[[memory:R99]]';
  for (let split = 0; split <= input.length; split++) {
    const decoder = new MemoryCitationDecoder([{ref:'R1',id:'source'}]);
    const text = decoder.push(input.slice(0,split)) + decoder.push(input.slice(split)) + decoder.push('',true);
    assert.equal(text, '之前你说过喜欢雨声。要不要放一点？');
    assert.equal(decoder.selected()[0].id, 'source');
  }
  const unused = new MemoryCitationDecoder([{ref:'R1',id:'source'}]); unused.push('我陪你待一会儿。',true); assert.equal(unused.selected().length,0);
  const sources = [{id:'s',quote:'我喜欢听雨点落在松针上的声音。'}];
  assert.equal(matchingMemorySources('记得，雨点落在松针上的声音。','今天睡不着',sources).length,1);
  assert.equal(matchingMemorySources('我陪你待一会儿。','今天睡不着',sources).length,0);
  assert.equal(matchingMemorySources('你刚说雨点落在松针上。','雨点落在松针上',sources).length,0);
});
test('sleep topic recalls sound preference; feedback prevents recall through both archive and recent history', () => {
  const m = createMemoryAgent(':memory:');
  try {
    for (const [i, action] of ['changed','wrong','forget'].entries()) {
      const content = `我喜欢雨声${i}。`;
      m.archive({id:'s'+i,conversation:'a',role:'user',content});
      m.accept('s'+i,[{evidence:content,kind:'preference'}]);
      m.confirm(m.proposals('a')[0].id,true);
      assert.ok(m.recall('今天睡不着').sources.some(s => s.id === 's'+i));
      m.feedback('s'+i,action);
      assert.equal(m.source('s'+i),null);
      assert.ok(!m.context('睡不着').includes(content));
      assert.deepEqual(m.filterRows([{role:'user',content},{role:'assistant',content:'记下了'},{role:'user',content:'新话题'}]),[{role:'user',content:'新话题'}]);
      m.accept('s'+i,[{evidence:content,kind:'preference'}]);
      assert.equal(m.source('s'+i),null);
    }
    assert.ok(!m.search('雨声2').some(row => row.id === 's2'));
  } finally {m.close()}
});

test('cross-session archive, exact provenance, role isolation, restart and cascading erasure', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'memory-agent-')); const path = join(dir, 'memory.sqlite');
  let m = createMemoryAgent(path, { extract: async () => [] });
  try {
    m.archive({ id: 'one', conversation: 'a', role: 'user', content: '我以前喜欢雨声，现在不喜欢雨声。' });
    m.archive({ id: 'two', conversation: 'b', role: 'assistant', content: '你喜欢雨声。' });
    m.accept('one', [{ evidence: '现在不喜欢雨声', kind: 'correction', tags: ['雨声'] }, { evidence: '喜欢大海', kind: 'preference', tags: [] }]);
    m.accept('two', [{ evidence: '你喜欢雨声', kind: 'preference' }]);
    assert.equal(m.status().atoms, 0);
    assert.equal(m.source('one'),null);
    m.confirm(m.proposals('a')[0].id,true);
    assert.equal(m.status().atoms,1);
    assert.match(m.context('雨声'), /现在不喜欢雨声/);
    assert.ok(!m.context('雨声').includes('你喜欢雨声。'));
    assert.equal(m.search('雨声').length, 2);
    const atom = m.search('雨声').find(r => r.id === 'one').atoms[0];
    m.review(atom.id, 'superseded'); assert.equal(m.source('one'),null);
    m.close(); m = createMemoryAgent(path);
    assert.equal(m.status().archive, 2);
    m.removeConversation('a'); assert.equal(m.status().atoms, 0);
    assert.ok(!m.context('雨声').includes('现在不喜欢'));
  } finally { m.close(); rmSync(dir, { recursive: true, force: true }); }
});
test('persistent queue retries three times, supports retry and stop switch', async () => {
  const m = createMemoryAgent(':memory:', { extract: async () => { throw new Error('offline'); } });
  try {
    m.archive({ conversation: 'a', role: 'user', content: '我今天很累。' });
    m.configure(false); await m.tick(); assert.equal(m.status().jobs[0].job, 'pending');
    m.configure(true); await m.tick(); await m.tick(); await m.tick();
    assert.equal(m.status().jobs[0].job, 'failed'); m.retry(); assert.equal(m.status().jobs[0].job, 'pending');
  } finally { m.close(); }
});
test('deleted source cannot be recreated by a late extraction result', async () => {
  let release;
  const m = createMemoryAgent(':memory:', { extract: () => new Promise(resolve => { release = resolve; }) });
  m.archive({ conversation: 'gone', role: 'user', content: '我喜欢雨声' });
  const work = m.tick(); m.removeConversation('gone');
  release([{ evidence: '我喜欢雨声', kind: 'preference', tags: ['雨声'] }]); await work;
  assert.equal(m.status().archive, 0); assert.equal(m.status().atoms, 0); m.close();
});


test('recency decays and explicit confirmation raises memory weight',()=>{
 const now=Date.parse('2026-11-20T12:00:00Z');
 const score=(createdAt,confirmed=false)=>memoryScore({now,relevance:.8,importance:.85,createdAt,confirmed});
 assert.ok(score('2026-11-19T12:00:00Z')>score('2025-11-20T12:00:00Z'));
 assert.ok(score('2026-11-19T12:00:00Z',true)>score('2026-11-19T12:00:00Z'));
});
test('durable facts await consent; repeated mentions deduplicate without merging contradictions',()=>{
 const m=createMemoryAgent(':memory:');
 try {
  for(const [id,content] of [['a','我喜欢听雨声。'],['b','我喜欢听雨声！'],['c','我不喜欢听雨声。']]) {
   m.archive({id,conversation:id,role:'user',content});m.accept(id,[{evidence:content,kind:'preference',tags:['雨声']}]);
  }
  assert.equal(m.status().atoms,0); assert.equal(m.status().awaitingConfirmation,2);
  assert.equal(m.recall('雨声').sources.length,0);
  const proposal=m.proposals('b')[0];assert.equal(proposal.id,m.proposals('a')[0].id);
  assert.throws(()=>m.confirm(proposal.id,'yes'));
  m.confirm(proposal.id,true);assert.equal(m.status().atoms,1); assert.ok(m.source('a'));assert.ok(m.source('b'));
  m.confirm(m.proposals('c')[0].id,false);assert.equal(m.source('c'),null);
  assert.throws(()=>m.confirm(proposal.id,true));
  m.archive({id:'question',conversation:'a',role:'user',content:'你还记得我喜欢什么声音吗？'});
  m.accept('question',[{evidence:'你还记得我喜欢什么声音吗',kind:'preference'}]);
  assert.equal(m.proposals('a').length,0);
 }finally{m.close()}
});

test('hybrid retrieval admits semantic matches without keywords and rechecks consent and erasure',()=>{
 const m=createMemoryAgent(':memory:');
 try{
  const quote='上周我给整个部门做项目汇报时很紧张。';
  m.archive({id:'presentation',conversation:'a',role:'user',content:quote});
  m.accept('presentation',[{kind:'event',evidence:quote,tags:['汇报']}]);
  const preference='我喜欢听雨声。';m.archive({id:'pending',conversation:'a',role:'user',content:preference});m.accept('pending',[{kind:'preference',evidence:preference}]);
  assert.equal(m.search('明天的演讲让我忐忑').length,0);
  const hits=[{id:'presentation',similarity:.9},{id:'pending',similarity:.99},{id:'missing',similarity:1}];
  const recalled=m.recall('明天的演讲让我忐忑',null,hits);
  assert.equal(recalled.sources.length,1);assert.equal(recalled.sources[0].id,'presentation');
  assert.ok(!m.vectorDocuments().some(d=>d.id==='pending'));
  m.feedback('presentation','forget');
  assert.equal(m.recall('明天的演讲让我忐忑',null,hits).sources.length,0);
  assert.ok(!m.vectorDocuments().some(d=>d.id==='presentation'));
 }finally{m.close()}
});

test('continuity notebook projection uses only confirmed live facts and respects corrections and refusal',()=>{
 const m=createMemoryAgent(':memory:');try{
  const quote='我一直喜欢下雨的声音。';m.archive({id:'core-source',conversation:'core',role:'user',content:quote});m.accept('core-source',[{kind:'preference',evidence:quote,lifetime:'durable',value:'retain'}]);
  assert.deepEqual(m.continuityFacts('雨声'),[]);const proposal=m.proposals('core')[0];m.confirm(proposal.id,true);
  const fact=m.continuityFacts('雨声')[0];assert.equal(fact.id,proposal.id);assert.equal(fact.sourceId,'core-source');assert.equal(fact.quote,quote);
  m.feedback('core-source','changed');assert.equal(m.continuityFact(fact.id,'雨声'),null);assert.deepEqual(m.continuityFacts('雨声'),[]);
 }finally{m.close();}
});
