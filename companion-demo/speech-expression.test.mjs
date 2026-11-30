import test from'node:test';import assert from'node:assert/strict';
import{speechExpression,speechDelivery}from'./public/speech-expression.js';import{StreamingSpeaker}from'./public/pipecat-call.js';import{ChatTTSSpeaker}from'./public/chattts-speaker.js';

test('delivery varies prosody without replacing the selected speaker',()=>{
 assert.ok(speechDelivery('太好了！').speed>speechDelivery('晚安。').speed);
 assert.ok(speechDelivery('太好了！').rate>speechDelivery('晚安。').rate);
 assert.equal(speechDelivery('不开心也没关系。','happy').expression,'concerned');
 assert.equal(speechDelivery('嗯。','[speed_9]').expression,'gentle');
});

test('system voice uses sentence delivery and snapshots hints before later model events',async()=>{
 const old=globalThis.SpeechSynthesisUtterance;globalThis.SpeechSynthesisUtterance=class{};
 try{const spoken=[],faces=[],voice={lang:'zh-CN'};
 const speaker=new StreamingSpeaker({synth:{speak:u=>spoken.push(u),cancel(){}},voice,style:{rate:1,pitch:1.3},onSentenceStart:(text,hint)=>faces.push(hint)});
 speaker.setExpressionHint('happy');speaker.push('那就从这件事开始吧。');speaker.setExpressionHint('concerned');
 spoken[0].onstart();assert.deepEqual(faces,['happy']);assert.equal(spoken[0].voice,voice);assert.ok(spoken[0].pitch<=1.15);
 speaker.push('晚安。');spoken[0].onend();spoken[1].onstart();assert.ok(spoken[1].rate<spoken[0].rate);assert.equal(spoken[1].voice,voice);speaker.cancel();
 }finally{globalThis.SpeechSynthesisUtterance=old;}
});

test('ChatTTS API receives each sentence expression, and later hints cannot change queued faces',async t=>{
 t.mock.timers.enable({apis:['setTimeout']});const requests=[],faces=[];
 const {speaker,context,sources}=audioHarness((text,hint)=>faces.push(hint));const fetcher=speaker.fetcher;
 speaker.fetcher=(url,options)=>{requests.push(JSON.parse(options.body));return fetcher(url,options);};
 speaker.setExpressionHint('happy');speaker.push('那就先从这件事情开始说起来吧。');await new Promise(r=>setImmediate(r));speaker.setExpressionHint('sleepy');
 context.currentTime=.025;t.mock.timers.tick(25);assert.deepEqual(faces,['happy']);assert.equal(requests[0].expression,'happy');assert.equal(requests[0].style,'soft');
 speaker.push('晚安，做个好梦。');const finishing=speaker.finish();await new Promise(r=>setImmediate(r));assert.equal(requests[1].expression,'sleepy');assert.equal(requests[1].style,'soft');
 speaker.cancel();await finishing;
});

test('spoken delivery follows sentence cues, preserves care and negation, and uses the model hint as fallback',()=>{
 assert.equal(speechExpression('终于做到了，真替你高兴！'),'happy');
 assert.equal(speechExpression('被忽略确实会委屈，我在。','happy'),'concerned');
 assert.equal(speechExpression('不开心也没关系，不必勉强自己。','happy'),'concerned');
 assert.equal(speechExpression('今天辛苦了，我们慢慢聊。'),'gentle');
 assert.equal(speechExpression('晚安，好好休息吧。'),'sleepy');
 assert.equal(speechExpression('想听听那个故事后来怎么样了？'),'curious');
 assert.equal(speechExpression('那就从这件事开始吧。','listening'),'listening');
 assert.equal(speechExpression('那就从这件事开始吧。','move_motor'),'gentle');
});

test('system voice changes expression on actual utterance start and ignores callbacks after interruption',async()=>{
 const old=globalThis.SpeechSynthesisUtterance;globalThis.SpeechSynthesisUtterance=class{};
 try{const spoken=[],faces=[];const speaker=new StreamingSpeaker({synth:{speak:u=>spoken.push(u),cancel(){}},voice:{lang:'zh-CN'},style:{rate:1,pitch:1},onSentenceStart:(text,hint)=>faces.push(speechExpression(text,hint))});
  speaker.push('太好了！今天辛苦了，先休息吧。');assert.deepEqual(faces,[]);assert.equal(spoken.length,1);
  spoken[0].onstart();assert.deepEqual(faces,['happy']);spoken[0].onend();assert.equal(spoken.length,2);assert.equal(faces.length,1);
  spoken[1].onstart();assert.deepEqual(faces,['happy','sleepy']);speaker.cancel();spoken[1].onstart();spoken[1].onend();await speaker.finish();assert.equal(faces.length,2);
 }finally{globalThis.SpeechSynthesisUtterance=old;}
});

function audioHarness(onSentenceStart){
 const sources=[],context={currentTime:0,destination:{},createBuffer:(c,n,r)=>({duration:n/r,getChannelData:()=>new Float32Array(n)}),createBufferSource(){const source={connect(){},disconnect(){},start(at){this.at=at;},stop(){}};sources.push(source);return source;}};
 const fetcher=async()=>({ok:true,body:new ReadableStream({start(c){c.enqueue(new TextEncoder().encode('data: '+JSON.stringify({type:'audio',pcm:Buffer.alloc(48000).toString('base64'),sampleRate:24000})+'\n\ndata: {"type":"done"}\n\n'));c.close();}})});
 const speaker=new ChatTTSSpeaker({context,style:'soft',onSentenceStart,fetcher});return{speaker,context,sources};
}

test('ChatTTS expressions follow the AudioContext playback queue rather than synthesis completion',async t=>{
 t.mock.timers.enable({apis:['setTimeout']});const faces=[],{speaker,context,sources}=audioHarness((text,hint)=>faces.push(speechExpression(text,hint)));
 speaker.push('太好了！今天辛苦了，先休息一下吧。');await new Promise(r=>setImmediate(r));assert.equal(sources.length,2);assert.deepEqual(faces,[]);
 context.currentTime=.025;t.mock.timers.tick(25);assert.deepEqual(faces,['happy']);
 context.currentTime=1.025;t.mock.timers.tick(1000);assert.deepEqual(faces,['happy','sleepy']);
 const finish=speaker.finish();for(const source of sources)source.onended();await finish;assert.equal(speaker.expressionTimers.size,0);
});

test('interrupting ChatTTS removes future expression changes as well as future audio',async t=>{
 t.mock.timers.enable({apis:['setTimeout']});const faces=[],{speaker,context}=audioHarness(text=>faces.push(speechExpression(text)));
 speaker.push('太好了！今天辛苦了，先休息一下吧。');await new Promise(r=>setImmediate(r));context.currentTime=.025;t.mock.timers.tick(25);assert.deepEqual(faces,['happy']);
 speaker.cancel();context.currentTime=3;t.mock.timers.tick(3000);await speaker.finish();assert.deepEqual(faces,['happy']);assert.equal(speaker.expressionTimers.size,0);
});
