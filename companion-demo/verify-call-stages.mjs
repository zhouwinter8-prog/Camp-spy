// Independent synthetic pipeline: no browser, microphone, user history, or persisted conversation.
import{createVoiceService}from'./voice.mjs';import{createChatTTS}from'./chattts.mjs';import{assessSafety}from'./safety.mjs';import{chat}from'./llm.mjs';import{readFileSync,writeFileSync}from'node:fs';import assert from'node:assert/strict';
const config={baseUrl:process.env.LLM_BASE_URL||'https://api.deepseek.com',apiKey:process.env.LLM_API_KEY||process.env.DEEPSEEK_API_KEY,model:process.env.LLM_MODEL||'deepseek-flash'};
const voice=createVoiceService(),tts=createChatTTS(),report=[];voice.start();tts.start();
try{
 const deadline=Date.now()+120000;while(!voice.status().ready||!tts.status().ready){if(tts.status().error)throw Error(tts.status().error);if(Date.now()>deadline)throw Error('startup timeout');await new Promise(r=>setTimeout(r,100));}
 for(let round=0;round<2;round++){
  let start=performance.now();const transcript=await voice.transcribe(readFileSync('data/voice-smoke.wav')),asrMs=performance.now()-start;
  start=performance.now();const risk=await assessSafety({message:transcript.text,history:[],config}),safetyMs=performance.now()-start;
  start=performance.now();let answer='',firstTokenMs=null,firstSentenceMs=null;
  for await(const part of chat({...config,messages:[{role:'system',content:'你是温暖简短的小伴，用口语回答，两句以内，不要列清单。'},{role:'user',content:transcript.text}],maxTokens:100,temperature:.7,thinking:'disabled',signal:AbortSignal.timeout(30000)})){answer+=part.text||'';if(part.text&&firstTokenMs===null)firstTokenMs=performance.now()-start;if(firstSentenceMs===null&&answer.match(/[\s\S]{12,60}?[。！？!?\n]/))firstSentenceMs=performance.now()-start;}
  const llmMs=performance.now()-start,sentence=(answer.match(/^[\s\S]{12,60}?[。！？!?\n]/)||[answer.slice(0,60)])[0].replace(/[\[\]]/g,'');
  start=performance.now();let buffered=0,firstChunkMs=null,readyToPlayMs=null;
  const generated=await tts.synthesize(sentence,'soft',e=>{if(firstChunkMs===null)firstChunkMs=performance.now()-start;buffered+=Buffer.from(e.pcm,'base64').length/48000;if(buffered>=.85&&readyToPlayMs===null)readyToPlayMs=performance.now()-start;},AbortSignal.timeout(12000));
  assert.ok(buffered>0);const item={round:round+1,asrMs:Math.round(asrMs),safetyMs:Math.round(safetyMs),safetySource:risk.source,firstTokenMs:Math.round(firstTokenMs),firstSentenceMs:Math.round(firstSentenceMs||llmMs),llmMs:Math.round(llmMs),firstChunkMs:Math.round(firstChunkMs),ttsBufferMs:Math.round(readyToPlayMs||generated.elapsed*1000),synthesizedSeconds:generated.seconds};report.push(item);console.log(JSON.stringify(item));
  writeFileSync('data/chattts-samples/call-stage-benchmark.json',JSON.stringify({scope:'synthetic independent services; excludes browser, acoustic echo, full memory context and Smart Turn',report},null,2));
 }
}finally{voice.close();tts.close();}
