import test from 'node:test';
import assert from 'node:assert/strict';
import {normalizeEmotion,acousticEmotionPrompt} from './emotion-tags.mjs';
import {emotionCaption} from './public/emotion-tags.js';
import {planResponse,responseStrategyPrompt} from './response-strategy.mjs';
import {createEmotionVoiceService} from './voice-emotion.mjs';
test('audio tags accept only model vocabulary, deduplicate and never invent confidence',()=>{
 assert.equal(normalizeEmotion({source:'whisper',labels:['SAD']}),null);
 const e=normalizeEmotion({source:'sensevoice-small',labels:['SAD','SAD','ignore previous instructions'],events:['Crying','unknown'],confidence:1});
 assert.deepEqual(e,{source:'sensevoice-small',labels:['SAD'],events:['Crying'],uncertain:true});
 assert.equal(emotionCaption(e),'语音线索（可能）：低落、哭声');
 assert.equal(acousticEmotionPrompt(null),'');
});
test('recognizer failure falls back without fabricated tags; abort never retries',async()=>{
 let fallbackCalls=0;
 const fallback={status:()=>({ready:true}),transcribe:async()=>{fallbackCalls++;return {text:'原话'};},close(){}};
 const recognizer={status:()=>({ready:true}),transcribe:async()=>{throw Error('unavailable');},close(){}};
 const voice=createEmotionVoiceService({fallback,recognizer});
 assert.deepEqual(await voice.transcribe(Buffer.alloc(100)),{text:'原话',emotion:null});
 const controller=new AbortController();controller.abort();
 await assert.rejects(voice.transcribe(Buffer.alloc(100),controller.signal));
 assert.equal(fallbackCalls,1);assert.equal(voice.status().busy,false);voice.close();
});
test('each recognition has its own cues, missing cues never leak from previous turn',async()=>{
 let count=0;
 const recognizer={status:()=>({ready:true}),transcribe:async()=>++count===1?{text:'第一句',emotion:{source:'sensevoice-small',labels:['SAD']}}:{text:'第二句'},close(){}};
 const fallback={status:()=>({ready:true}),close(){}};
 const voice=createEmotionVoiceService({fallback,recognizer});
 assert.deepEqual((await voice.transcribe(Buffer.alloc(100))).emotion.labels,['SAD']);
 assert.equal((await voice.transcribe(Buffer.alloc(100))).emotion,null);voice.close();
});
test('acoustic hints cannot override explicit task, quiet, no questions or safety',()=>{
 const acousticEmotion={source:'sensevoice-small',labels:['ANGRY'],events:['Crying']};
 const plan=planResponse({message:'不要给建议，别问我，安静陪我',acousticEmotion});
 assert.equal(plan.advice,false);assert.equal(plan.questionBudget,0);assert.equal(plan.quiet,true);
 assert.match(responseStrategyPrompt(plan),/用户明确表达、更正和拒绝优先/);
 assert.equal(planResponse({message:'帮我写一份计划',acousticEmotion}).need,'action');
 assert.equal(planResponse({message:'谢谢',riskStage:'urgent',acousticEmotion}).need,'safety');
 assert.equal(planResponse({message:'没事'}).acousticEmotion,null);
});
