import test from'node:test';import assert from'node:assert/strict';import{ChatTTSSpeaker}from'./public/chattts-speaker.js';
test('ChatTTS streamed PCM starts before completion; cancelling stops scheduled audio and HTTP synthesis',async()=>{
 let stream,aborted=false,stopped=0,played=0;const sources=[];
 const context={currentTime:0,destination:{},createBuffer:(channels,n,rate)=>({duration:n/rate,getChannelData:()=>new Float32Array(n)}),createBufferSource:()=>{const source={connect(){},disconnect(){},start(){played++;},stop(){stopped++;}};sources.push(source);return source;}};
 const speaker=new ChatTTSSpeaker({context,style:'soft',fetcher:async(url,options)=>{options.signal.addEventListener('abort',()=>{aborted=true;stream.error(Error('abort'));});return{ok:true,body:new ReadableStream({start(c){stream=c;}})};}});
 speaker.push('你好呀，我是小伴。今天辛苦了。');await new Promise(r=>setImmediate(r));
 stream.enqueue(new TextEncoder().encode('data: '+JSON.stringify({type:'audio',pcm:Buffer.alloc(48000).toString('base64'),sampleRate:24000})+'\n\n'));await new Promise(r=>setImmediate(r));assert.equal(played,1);
 const finished=speaker.finish();speaker.cancel();await finished;assert.equal(stopped,1);assert.equal(aborted,true);speaker.push('不该播出的旧回复。');assert.equal(played,1);
});

test('default browser fetch retains the Window receiver when used by a speaker',async()=>{
 const original=globalThis.fetch;let requested=false;
 globalThis.fetch=async function(url){assert.equal(this,globalThis,'browser fetch must be invoked on its global object');requested=true;assert.equal(url,'/api/tts');return{ok:true,body:new ReadableStream({start(controller){controller.enqueue(new TextEncoder().encode('data: {"type":"done"}\n\n'));controller.close();}})};};
 try{const speaker=new ChatTTSSpeaker({context:{},style:'soft'});speaker.push('你好呀。');await speaker.finish();assert.equal(requested,true);}finally{globalThis.fetch=original;}
});


test('jitter buffer waits for a reservoir, schedules contiguous audio, and reports heard only after playback',async()=>{
 let stream;const sources=[],heard=[];
 const context={currentTime:0,destination:{},createBuffer:(c,n,r)=>({duration:n/r,getChannelData:()=>new Float32Array(n)}),createBufferSource:()=>{const source={connect(){},disconnect(){},start(at){this.at=at;},stop(){}};sources.push(source);return source;}};
 const speaker=new ChatTTSSpeaker({context,style:'soft',onHeard:text=>heard.push(text),fetcher:async()=>({ok:true,body:new ReadableStream({start(c){stream=c;}})})});
 speaker.push('今天辛苦了，我们可以慢慢聊。');await new Promise(r=>setImmediate(r));
 const emit=e=>stream.enqueue(new TextEncoder().encode('data: '+JSON.stringify(e)+'\n\n'));
 emit({type:'audio',pcm:Buffer.alloc(24000).toString('base64'),sampleRate:24000});await new Promise(r=>setImmediate(r));assert.equal(sources.length,0);
 context.currentTime=.35;emit({type:'audio',pcm:Buffer.alloc(24000).toString('base64'),sampleRate:24000});await new Promise(r=>setImmediate(r));assert.equal(sources.length,2);assert.equal(sources[1].at,sources[0].at+.5);
 emit({type:'done'});stream.close();const finished=speaker.finish();await new Promise(r=>setImmediate(r));assert.equal(heard.length,0);sources[0].onended();sources[1].onended();await finished;assert.equal(heard.length,1);
});

test('cancellation discards unplayed jitter buffer without starting a source',async()=>{
 let stream,played=0;
 const context={currentTime:0,createBuffer:(c,n,r)=>({duration:n/r,getChannelData:()=>new Float32Array(n)}),createBufferSource(){played++;return{};}};
 const speaker=new ChatTTSSpeaker({context,style:'soft',fetcher:async(url,options)=>{options.signal.addEventListener('abort',()=>stream.error(Error('abort')));return{ok:true,body:new ReadableStream({start(c){stream=c;}})};}});
 speaker.push('今天辛苦了，我们可以慢慢聊。');await new Promise(r=>setImmediate(r));stream.enqueue(new TextEncoder().encode('data: '+JSON.stringify({type:'audio',pcm:Buffer.alloc(12000).toString('base64'),sampleRate:24000})+'\n\n'));await new Promise(r=>setImmediate(r));assert.equal(speaker.pending.length,1);speaker.cancel();await speaker.finish();assert.equal(speaker.pending.length,0);assert.equal(played,0);
});
