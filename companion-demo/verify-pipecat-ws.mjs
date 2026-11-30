import WebSocket from 'ws';
import {readFileSync}from'node:fs';
import assert from 'node:assert/strict';
const base=process.env.VERIFY_BASE||'http://127.0.0.1:8790';
const state=await(await fetch(base+'/api/call/status')).json();assert.ok(state.installed&&state.voice&&!state.active,'live call must be idle and ready');
const ws=new WebSocket(base.replace(/^http/,'ws')+'/api/call/live',{headers:{Origin:base}});let streaming=false,heardTranscript=false,started=0;
const done=new Promise((resolve,reject)=>{
 const deadline=setTimeout(()=>reject(Error('live websocket timeout')),30000);
 ws.on('error',reject);
 ws.on('message',async raw=>{
  const event=JSON.parse(raw);if(event.type==='error'){clearTimeout(deadline);reject(Error(event.error));return;}
  if(event.type==='speech-start'){started++;if(heardTranscript){clearTimeout(deadline);resolve();}}
  if(event.type==='transcript'){assert.match(event.text,/你好|今天|聊天/);heardTranscript=true;}
  if(event.type==='ready'&&!streaming){
   streaming=true;
   const voice=readFileSync('data/voice-smoke-pcm16.raw');
   const pcm=Buffer.concat([Buffer.alloc(12000),voice,Buffer.alloc(80000),voice,Buffer.alloc(32000)]);
   for(let i=0;i<pcm.length&&ws.readyState===1;i+=1024){const chunk=Buffer.alloc(1024);pcm.copy(chunk,0,i,i+1024);ws.send(chunk);await new Promise(r=>setTimeout(r,32));}
  }
 });
});
try{await done;assert.ok(started>=2);console.log('PASS real WebSocket PCM → Pipecat/Silero → Whisper transcript → second speech-start interruption event');}finally{ws.close();}
await new Promise(r=>setTimeout(r,500));assert.equal((await(await fetch(base+'/api/call/status')).json()).active,false);
console.log('PASS live call cleanup after disconnect; no microphone captured');
