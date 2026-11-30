import {createChatTTS} from './chattts.mjs';
import {mkdirSync,writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const tts=createChatTTS();tts.start();
function wav(pcm){const h=Buffer.alloc(44);h.write('RIFF');h.writeUInt32LE(pcm.length+36,4);h.write('WAVEfmt ',8);h.writeUInt32LE(16,16);h.writeUInt16LE(1,20);h.writeUInt16LE(1,22);h.writeUInt32LE(24000,24);h.writeUInt32LE(48000,28);h.writeUInt16LE(2,32);h.writeUInt16LE(16,34);h.write('data',36);h.writeUInt32LE(pcm.length,40);return Buffer.concat([h,pcm]);}
try{
 const deadline=Date.now()+180000;
 while(!tts.status().ready){if(tts.status().error)throw Error(tts.status().error);if(Date.now()>deadline)throw Error('startup timeout');await new Promise(r=>setTimeout(r,250));}
 const report=[];mkdirSync('data/chattts-samples',{recursive:true});
 for(const expression of ['happy','curious','concerned','sleepy']){
  const chunks=[];const result=await tts.synthesize('这件事我们可以接着聊。','soft',e=>chunks.push(Buffer.from(e.pcm,'base64')),AbortSignal.timeout(20000),expression);
  assert.equal(result.expression,expression);assert.ok(result.seconds>0);assert.ok(chunks.length>0);
  const file=`data/chattts-samples/delivery-${expression}.wav`;writeFileSync(file,wav(Buffer.concat(chunks)));report.push({expression,speed:result.speed,seconds:result.seconds,elapsed:result.elapsed,firstChunk:result.firstChunk});
 }
 writeFileSync('data/chattts-samples/delivery-verification.json',JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));
}finally{tts.close();}
