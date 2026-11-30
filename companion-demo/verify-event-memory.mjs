import {createMemoryAgent}from './memory-agent.mjs';
import {buildPersona,ExpressionDecoder}from './companion.mjs';
import {MemoryCitationDecoder,matchingMemorySources}from './memory-citations.mjs';
import {planResponse,responseStrategyPrompt}from './response-strategy.mjs';
import {chat}from './llm.mjs';import assert from'node:assert/strict';import{mkdirSync,writeFileSync}from'node:fs';
const config={baseUrl:process.env.LLM_BASE_URL||'https://api.deepseek.com',apiKey:process.env.LLM_API_KEY||process.env.DEEPSEEK_API_KEY,model:process.env.LLM_MODEL||'deepseek-flash'};
if(!config.apiKey)throw Error('Missing configured model key');
const m=createMemoryAgent(':memory:');
try{
 const quote='周五要汇报，有点紧张，但别一直催我。';m.archive({id:'synthetic-preparation',conversation:'before',role:'user',content:quote,created_at:'2026-11-20T00:00:00Z'});m.accept('synthetic-preparation',[{evidence:quote,kind:'event'}]);
 const message='汇报结束了。',memory=m.recall(message),plan=planResponse({message,memorySources:memory.sources,eventAmbiguity:memory.eventMemory?.ambiguous});
 const expression=new ExpressionDecoder(),citations=new MemoryCitationDecoder(memory.sources);let answer='',finish;
 for await(const part of chat({...config,messages:[{role:'system',content:buildPersona()+memory.prompt},{role:'system',content:responseStrategyPrompt(plan)},{role:'user',content:message}],signal:AbortSignal.timeout(45000),temperature:.2,maxTokens:240,thinking:'disabled'})){
  if(part.text)answer+=citations.push(expression.push(part.text).text);if(part.finish)finish=part.finish;
 }
 answer+=citations.push(expression.push('',true).text);answer+=citations.push('',true);assert.equal(finish,'stop');
 const used=citations.selected().length?citations.selected():matchingMemorySources(answer,message,memory.sources);const report={answer,usedSources:used.map(s=>({id:s.id,quote:s.quote})),eventCount:m.events().length};
 mkdirSync('data/evaluations',{recursive:true});writeFileSync('data/evaluations/event-memory.json',JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));
 assert.ok(used.some(s=>s.id==='synthetic-preparation'),'Model did not cite preparation context');assert.ok(/紧张|之前|准备/.test(answer));
}finally{m.close()}
