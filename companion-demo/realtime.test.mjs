import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { StreamingSpeaker,initPipecatCall } from './public/pipecat-call.js';
import { ExpertBus,createAgentHub } from './agent-hub.mjs';
import { validateImages } from './vision.mjs';
import {readFileSync}from'node:fs';
import vm from 'node:vm';

test('streamed speech starts before model completion and cancellation drops all queued sentences',async()=>{
 const original=globalThis.SpeechSynthesisUtterance;globalThis.SpeechSynthesisUtterance=class{constructor(text){this.text=text;}};
 try{
  const spoken=[],heard=[];let cancels=0;
  const speaker=new StreamingSpeaker({synth:{speak:u=>spoken.push(u),cancel(){cancels++;}},voice:{lang:'zh-CN'},style:{rate:1,pitch:1},onHeard:t=>heard.push(t)});
  speaker.push('第一句话。后面还有一句。');assert.equal(spoken.length,1);
  const draining=speaker.finish();speaker.cancel();await draining;spoken[0].onend();speaker.push('旧回复不应再播。');
  assert.equal(spoken.length,1);assert.equal(cancels,1);assert.deepEqual(heard,[]);
 }finally{globalThis.SpeechSynthesisUtterance=original;}
});
test('PCM worklet resamples 48kHz into complete 16kHz frames without buffering whole turns',()=>{
 let Processor;const packets=[];
 const sandbox={AudioWorkletProcessor:class{constructor(){this.port={postMessage:b=>packets.push(new Int16Array(b))};}},sampleRate:48000,Int16Array,Math,registerProcessor:(name,type)=>{Processor=type;}};
 vm.runInNewContext(readFileSync(new URL('./public/call-pcm-worklet.js',import.meta.url),'utf8'),sandbox);
 const p=new Processor();for(let i=0;i<24;i++)p.process([[new Float32Array(128).fill(.5)]]);
 assert.equal(packets.length,2);assert.equal(packets[0].length,512);assert.ok(packets[0].every(v=>Math.abs(v-16383)<=1));
});
test('on-demand skills keep companion default, resume tasks, and stop coaching when user wants company',()=>{
 const db=new DatabaseSync(':memory:'),hub=createAgentHub(db);
 try{
  assert.equal(hub.prepare('a','auto','今天有点失落').agent,'companion');
  const task=hub.prepare('a','auto','帮我整理会议纪要');assert.equal(task.agent,'meeting');task.commit();
  assert.equal(hub.prepare('a','auto','再短一些').agent,'meeting');
  const rest=hub.prepare('a','auto','有点累，先别分析，陪我待会儿');assert.equal(rest.agent,'companion');rest.commit();
  assert.equal(hub.prepare('a','auto','嗯').agent,'companion');
 }finally{db.close()}
});
test('experts execute concurrently on the same bus',async()=>{
 const bus=new ExpertBus();let release;const gate=new Promise(r=>release=r);const started=[];
 bus.register('memory',async()=>{started.push('memory');await gate;return'原话';}).register('safety',async()=>{started.push('safety');release();return'none';});
 const result=await bus.run(['memory','safety'],{});assert.deepEqual(started,['memory','safety']);assert.equal(result.memory,'原话');assert.equal(result.safety,'none');
});
test('image inputs reject external links, forged types and oversize arrays',()=>{
 assert.throws(()=>validateImages(['https://example.com/image.png'],true));
 assert.throws(()=>validateImages(['data:image/png;base64,'+Buffer.alloc(30).toString('base64')],true));
 assert.deepEqual(validateImages([],false),[]);assert.throws(()=>validateImages(['not-an-image'],false),/尚未启用/);assert.throws(()=>validateImages([1,2,3,4],true));
});

test('opening the mouth during playback cancels generation, queued TTS and ignores late responses',async()=>{
 const keys=['document','window','navigator','localStorage','speechSynthesis','SpeechSynthesisUtterance','AudioContext','AudioWorkletNode','WebSocket','location'];
 const old=new Map(keys.map(k=>[k,Object.getOwnPropertyDescriptor(globalThis,k)]));const oldFetch=globalThis.fetch;
 const nodes=new Map(),node=id=>{if(!nodes.has(id))nodes.set(id,{value:'soft',dataset:{},textContent:'',setAttribute(){}});return nodes.get(id);};
 const audioSources=[],controls=[],expressions=[];let ws,stopped=0,ttsCancelled=0,audioCancelled=0,lateResolve,call,turns=0,closed=0;
 const track={enabled:true,stop(){stopped++;}},stream={getTracks:()=>[track],getAudioTracks:()=>[track]};
 class Socket{constructor(){ws=this;this.readyState=1;queueMicrotask(()=>this.onmessage?.({data:JSON.stringify({type:'ready'})}));}send(data){if(typeof data==='string')controls.push(JSON.parse(data));}close(){this.readyState=3;}}
 const globals={document:{getElementById:node,querySelectorAll:()=>[],addEventListener(){}},window:{addEventListener(){}},navigator:{mediaDevices:{getUserMedia:async()=>stream}},localStorage:{getItem:key=>key==='companion-tts-engine'?'system':null,setItem(){}},location:{origin:'http://localhost:8790'},WebSocket:Socket,
  SpeechSynthesisUtterance:class{},speechSynthesis:{getVoices:()=>[{name:'Huihui',lang:'zh-CN',localService:true}],addEventListener(){},removeEventListener(){},speak(u){utterances.push(u);},cancel(){ttsCancelled++;}},
  AudioContext:class{audioWorklet={addModule:async()=>{}};destination={};currentTime=0;async resume(){}async close(){closed++;}createMediaStreamSource(){return{connect(){},disconnect(){}}}createGain(){return{gain:{},connect(){},disconnect(){}}}createBuffer(_channels,length,rate){return{duration:length/rate,getChannelData:()=>new Float32Array(length)}}createBufferSource(){const source={connect(){},start(){},stop(){audioCancelled++;source.onended?.()},disconnect(){}};audioSources.push(source);return source;}},AudioWorkletNode:class{port={};connect(){}disconnect(){}}};
 try{
  for(const[k,value]of Object.entries(globals))Object.defineProperty(globalThis,k,{configurable:true,writable:true,value});globalThis.fetch=async(url)=>{if(url==='/api/tts/status')return{json:async()=>({ready:true,device:'cuda'})};if(url==='/api/call/status')return{json:async()=>({installed:true,voice:true})};const pcm=btoa(String.fromCharCode(...new Uint8Array(9600)));const payload=[{type:'audio',pcm,sampleRate:24000},{type:'done'}].map(event=>'data: '+JSON.stringify(event)+'\n\n').join('');let read=false;return{ok:true,body:{getReader:()=>({read:async()=>read?{done:true}:{done:(read=true)&&false,value:new TextEncoder().encode(payload)}})}};};
  call=initPipecatCall({onExpression:value=>expressions.push(value),onActive(){},onStop(){call?.setBusy(false);},onTurn:async(text,callbacks)=>{turns++;call.setBusy(true);callbacks.onExpression?.('happy');callbacks.onDelta('我还没有说完。后面还有很长一段。');return new Promise(r=>lateResolve=r);}});
  await new Promise(r=>setImmediate(r));const connecting=node('call-start').onclick();await new Promise(r=>setImmediate(r));
  assert.ok(ws);ws.onmessage({data:JSON.stringify({type:'speech-start'})});await connecting;
  ws.onmessage({data:JSON.stringify({type:'transcript',text:'你好'})});await new Promise(r=>setImmediate(r));assert.equal(turns,1);assert.notEqual(expressions.at(-1),'happy');
  const mutedBefore=ttsCancelled;node('call-mute').onclick();assert.equal(ttsCancelled,mutedBefore);node('call-mute').onclick();
  const before=audioCancelled;ws.onmessage({data:JSON.stringify({type:'speech-start'})});assert.ok(audioCancelled>before);assert.match(node('call-status').textContent,/你说/);assert.equal(expressions.at(-1),'listening');
  lateResolve({ok:true,text:'这段迟到的旧回复不能恢复播放'});await new Promise(r=>setImmediate(r));assert.match(node('call-status').textContent,/你说/);assert.equal(expressions.at(-1),'listening');
  node('call-interruption').value='manual';node('call-interruption').onchange();assert.ok(controls.some(c=>c.type==='interruption-profile'&&c.profile==='manual'));
  // Complete a fresh reply after interruption; completion must return to listening.
  ws.onmessage({data:JSON.stringify({type:'transcript',text:'继续聊'})});await new Promise(r=>setImmediate(r));
  while(audioSources.length)audioSources.shift().onended?.();call.setBusy(false);lateResolve({ok:true,text:'好的，我在听。'});await new Promise(r=>setImmediate(r));
  assert.equal(call.active(),true);assert.equal(node('call-panel').dataset.phase,'listening');
  // An unsuccessful model response also leaves the call connected.
  ws.onmessage({data:JSON.stringify({type:'transcript',text:'再说一句'})});await new Promise(r=>setImmediate(r));call.setBusy(false);lateResolve({ok:false});await new Promise(r=>setImmediate(r));
  assert.equal(call.active(),true);assert.equal(node('call-panel').dataset.phase,'listening');
  call.hangup();assert.equal(stopped,1);assert.equal(closed,1);assert.equal(ws.readyState,3);call.destroy();
 }finally{globalThis.fetch=oldFetch;for(const[k,descriptor]of old){if(descriptor)Object.defineProperty(globalThis,k,descriptor);else delete globalThis[k];}}
});
