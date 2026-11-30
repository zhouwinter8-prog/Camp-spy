// Synthetic end-to-end worker extraction + local graph + model response; no user data.
import {createMemoryAgent} from './memory-agent.mjs';
import {buildPersona,ExpressionDecoder} from './companion.mjs';
import {planResponse,responseStrategyPrompt} from './response-strategy.mjs';
import {chat} from './llm.mjs';
import {writeFileSync,mkdirSync} from 'node:fs';
import assert from 'node:assert/strict';
const config={baseUrl:process.env.LLM_BASE_URL||'https://api.deepseek.com',apiKey:process.env.LLM_API_KEY||process.env.DEEPSEEK_API_KEY,model:process.env.LLM_MODEL||'deepseek-flash'};
if(!config.apiKey)throw Error('Missing configured model key');
const m=createMemoryAgent(':memory:',{config});
try{
 const fixtures=['小林是我的同事。','小林和我一起做星河项目。','王姐是星河项目的负责人。'];
 for(const [index,content]of fixtures.entries()){
  const id='synthetic-'+index;m.archive({id,conversation:id,role:'user',content});await m.tick();
  const proposal=m.proposals(id)[0];assert.ok(proposal,'Expected consent proposal for explicit relationship');
  assert.equal(m.source(id),null);m.confirm(proposal.id,true);
 }
 const query='他今天又没回消息，我有点烦。',history=[{role:'user',content:'今天小林帮我协调了延期。'},{role:'assistant',content:'这次延期先有个着落了。'}];
 const recalled=m.recall(query,null,[],{history});assert.ok(recalled.relationships.needsClarification);assert.ok(recalled.sources.length);
 const plan=planResponse({message:query,history,memorySources:recalled.sources,relationshipAmbiguity:recalled.relationships.needsClarification});
 let answer='',finish;const decoder=new ExpressionDecoder();
 for await(const part of chat({...config,messages:[{role:'system',content:buildPersona()+recalled.prompt},...history,{role:'system',content:responseStrategyPrompt(plan)},{role:'user',content:query}],signal:AbortSignal.timeout(45000),maxTokens:280,temperature:.2,thinking:'disabled'})){
  if(part.text)answer+=decoder.push(part.text).text;if(part.finish)finish=part.finish;
 }
 answer+=decoder.push('',true).text;assert.equal(finish,'stop');assert.ok(answer.trim());
 const asksForIdentity=/小林/.test(answer)&&/[？?]|是在说|说的是|指的是/.test(answer);
 const report={confirmedRelations:m.relationships('小林').edges.length,pronounNeedsClarification:recalled.relationships.needsClarification,asksForIdentity,answer};
 mkdirSync('data/evaluations',{recursive:true});writeFileSync('data/evaluations/relationship-memory.json',JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));assert.ok(asksForIdentity,'Review identity clarification behavior');
}finally{m.close();}
