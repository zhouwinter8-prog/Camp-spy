import test from 'node:test';
import assert from 'node:assert/strict';
import {planResponse,responseStrategyPrompt,strategyMemory} from './response-strategy.mjs';
import {supportStrategies,supportReference} from './emotional-support.mjs';

test('ESConv reference exposes eight categories, without corpus import or model training',()=>{
 assert.equal(Object.keys(supportStrategies).length,8);assert.equal(supportReference.corpusImported,false);assert.equal(supportReference.weightTraining,false);
});
test('self-blame receives grounded affirmation rather than unsolicited planning',()=>{
 const p=planResponse({message:'今天又没做完，我真是个没用的人'});
 assert.equal(p.support.primary,'affirmation');assert.equal(p.advice,false);assert.equal(p.support.phase,'support');
 assert.match(responseStrategyPrompt(p),/不保证结果/);
});
test('reflection of feelings is distinct from paraphrasing and action',()=>{
 const p=planResponse({message:'被朋友忽略，今天特别委屈'});
 assert.equal(p.support.primary,'reflection');assert.equal(p.support.secondary,null);
 const analysis=planResponse({message:'帮我梳理一下为什么会这样'});
 assert.equal(analysis.support.primary,'paraphrase');assert.equal(analysis.advice,false);
 assert.equal(analysis.support.secondary,'clarification');
});
test('explicit help skips a mandatory emotional exploration phase',()=>{
 const p=planResponse({message:'别安慰我，直接告诉我怎么办'});
 assert.equal(p.support.primary,'suggestion');assert.equal(p.support.phase,'action');assert.equal(p.support.secondary,null);
});
test('negative feedback repairs understanding instead of repeating ineffective advice',()=>{
 const p=planResponse({message:'不是这个意思，你的建议没用',history:[{role:'assistant',content:'可以直接去和他聊聊。'}]});
 assert.equal(p.support.phase,'repair');assert.equal(p.support.repair,true);assert.equal(p.support.primary,'paraphrase');
 assert.match(responseStrategyPrompt(p),/停止重复刚才无效的建议/);
});
test('information and ordinary chat do not become a compulsory counseling workflow',()=>{
 assert.equal(planResponse({message:'什么是睡眠周期？'}).support.primary,'information');
 assert.equal(planResponse({message:'今天吃了一碗面'}).support.primary,'companionship');
 assert.equal(planResponse({message:'你也有过失恋的经历吗'}).support.selfDisclosure,false);
 assert.match(responseStrategyPrompt(planResponse({message:'你也失恋过吗'})),/不编造自我经历/);
});
test('support methods obey silence, question limits, and the existing safety path',()=>{
 const p=planResponse({message:'帮我梳理',history:[{role:'assistant',content:'刚才发生什么了？'}]});
 assert.equal(p.support.secondary,null);
 assert.equal(planResponse({message:'难过，安静陪我'}).support.phase,'presence');
 assert.equal(planResponse({message:'难过',riskStage:'urgent'}).support.primary,'existing-safety-policy');
});

test('ordinary sharing listens without unsolicited advice or a closing question',()=>{
 const p=planResponse({message:'刚从楼下买了一杯茶。'});
 assert.equal(p.need,'listen');assert.equal(p.questionBudget,0);assert.equal(p.advice,false);
 assert.match(responseStrategyPrompt(p),/不主动提问/);
});
test('distress invites specific comfort, while celebration keeps a happy expression',()=>{
 const p=planResponse({message:'今天又没完成计划，感觉自己挺没用的。'});
 assert.equal(p.need,'comfort');assert.equal(p.advice,false);assert.equal(p.expression,'concerned');
 assert.equal(planResponse({message:'终于把作业做完了，好开心！'}).expression,'happy');
});
test('explicit practical help overrides listening mode and a previous refusal',()=>{
 const p=planResponse({message:'现在帮我想想怎么办',mode:'listen',history:[{role:'user',content:'不要建议，先陪我'}]});
 assert.equal(p.need,'action');assert.equal(p.advice,true);
 assert.equal(planResponse({message:'别分析，也不要建议，我只是想说说怎么办都很累'}).advice,false);
});
test('reflection and light interaction do not default to coaching',()=>{
 assert.equal(planResponse({message:'帮我理清这件事为什么让我难受'}).need,'reflect');
 assert.equal(planResponse({message:'聊点轻松的，你先开口'}).need,'playful');
});
test('short follow-ups retain recent emotional context without making a lasting profile',()=>{
 const history=[{role:'user',content:'今天很委屈'},{role:'assistant',content:'被那样对待不好受。'}];
 assert.equal(planResponse({message:'嗯',history}).need,'comfort');
 assert.equal(planResponse({message:'嗯'}).need,'listen');
});
test('question budget prevents consecutive questions and respects a renewed invitation',()=>{
 const history=[{role:'user',content:'我很烦'},{role:'assistant',content:'是工作上的事吗？'}];
 assert.equal(planResponse({message:'对，帮我梳理一下',history}).questionBudget,0);
 assert.equal(planResponse({message:'你可以问我一个问题',history}).questionBudget,1);
 assert.equal(planResponse({message:'帮我分析，但别再问了'}).questionBudget,0);
 const refusal=[{role:'user',content:'不要再问问题了'}];
 assert.equal(planResponse({message:'嗯',history:refusal}).questionBudget,0);
 assert.equal(planResponse({message:'你可以问我一个问题',history:refusal}).questionBudget,1);
});
test('quiet companionship keeps silence, suppresses memory and does not assign tasks',()=>{
 const p=planResponse({message:'不想解释，安静陪我一会儿',mode:'solve',memorySources:[{id:'R1'}]});
 assert.equal(p.length,'brief');assert.equal(p.questionBudget,0);assert.equal(p.advice,false);assert.equal(p.memory.allowed,false);
 assert.equal(p.expression,'listening');
});
test('memory boundaries remove recalled context and source references, with no need to delete history',()=>{
 const recalled={prompt:'旧原话',sources:[{id:'s1'}]};
 for(const message of ['不要提之前的事','别翻旧账','只聊现在','不要调用记忆']){
  const p=planResponse({message,memorySources:recalled.sources});assert.equal(p.memory.allowed,false);
  assert.deepEqual(strategyMemory(p,recalled),{prompt:'',sources:[]});
 }
 const p=planResponse({message:'今天睡不着',memorySources:recalled.sources});assert.equal(p.memory.maxReferences,1);assert.equal(strategyMemory(p,recalled),recalled);
});
test('voice is brief and task outputs retain their necessary content',()=>{
 assert.equal(planResponse({message:'今天很累',channel:'voice-call'}).length,'brief');
 assert.equal(planResponse({message:'整理一下这些材料',agent:'meeting'}).length,'task');
 assert.equal(planResponse({message:'详细展开讲讲'}).length,'expanded');
});
test('safety and touch take priority over ordinary intentions and expose no memory details',()=>{
 const p=planResponse({message:'讲个笑话，不要问我',riskStage:'urgent',memorySources:[{id:'secret',content:'secret quote'}]});
 assert.equal(p.need,'safety');assert.equal(p.questionBudget,1);assert.equal(p.memory.allowed,false);
 assert.ok(!JSON.stringify(p).includes('secret'));
 assert.equal(planResponse({message:'（轻轻摸摸小伴）',touch:true}).need,'touch');
});
