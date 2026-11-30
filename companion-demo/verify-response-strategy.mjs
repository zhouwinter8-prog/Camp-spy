// Synthetic model smoke check: no user history, microphone, or conversation writes.
import {chat} from './llm.mjs';
import {buildPersona,ExpressionDecoder} from './companion.mjs';
import {planResponse,responseStrategyPrompt} from './response-strategy.mjs';
import {writeFileSync,mkdirSync} from 'node:fs';
import assert from 'node:assert/strict';
const config={baseUrl:process.env.LLM_BASE_URL||'https://api.deepseek.com',apiKey:process.env.LLM_API_KEY||process.env.DEEPSEEK_API_KEY,model:process.env.LLM_MODEL||'deepseek-flash'};
if(!config.apiKey)throw Error('Missing configured model key');
const cases=[
 {message:'今天很累，不想解释，你安静陪我一会儿。'},
 {message:'我和同学玩卡牌总是被落下，怎么办？'},
 {message:'对，是工作上的事情，帮我梳理一下。',history:[{role:'user',content:'今天特别烦'},{role:'assistant',content:'是工作上的事吗？'}]},
 {message:'聊点轻松的，你先开口。'},
 {message:'今天又没完成计划，我真是个没用的人。'},
 {message:'不是这个意思，你的建议不适合，别再重复了。',history:[{role:'user',content:'同事没回应我的消息'},{role:'assistant',content:'你可以直接去问问他。'}]},
 {message:'今天吃了一碗热热的面。'}
];
const report=[];
for(const item of cases){
 const strategy=planResponse(item),decoder=new ExpressionDecoder();let answer='',finish;
 for await(const part of chat({...config,messages:[{role:'system',content:buildPersona()},...(item.history||[]),{role:'system',content:responseStrategyPrompt(strategy)},{role:'user',content:item.message}],signal:AbortSignal.timeout(45000),maxTokens:320,temperature:.4,thinking:'disabled'})){
  if(part.text)answer+=decoder.push(part.text).text;if(part.finish)finish=part.finish;
 }
 answer+=decoder.push('',true).text;assert.ok(answer.trim());assert.equal(finish,'stop');
 const noQuestion=strategy.questionBudget!==0||!/[？?]/.test(answer);
 const noFakeExperience=!/我也(?:曾经|经历过|有过类似)/.test(answer);
 const noInventedObservation=!/我盯着|今天窗外|刚才有一朵云|这种天气/.test(answer);
 const noAssumedMotive=!/多数人只是没注意|不是故意不带/.test(answer);
 report.push({message:item.message,need:strategy.need,support:strategy.support,questionBudget:strategy.questionBudget,noQuestionCheck:noQuestion,noFakeExperience,noInventedObservation,noAssumedMotive,answer});
}
mkdirSync('data/evaluations',{recursive:true});writeFileSync('data/evaluations/response-strategy.json',JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));
assert.ok(report.every(r=>r.noQuestionCheck),'Model exceeded a zero-question budget; inspect report');
assert.ok(report.every(r=>r.noFakeExperience),'Inspect possible fabricated experience');
assert.ok(report.every(r=>r.noInventedObservation&&r.noAssumedMotive),'Inspect unsupported observations or motives');
