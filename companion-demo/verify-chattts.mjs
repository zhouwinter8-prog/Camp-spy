import{createChatTTS}from'./chattts.mjs';import{writeFileSync,mkdirSync}from'node:fs';import assert from'node:assert/strict';
const tts=createChatTTS();tts.start();
function wav(pcm){const h=Buffer.alloc(44);h.write('RIFF');h.writeUInt32LE(pcm.length+36,4);h.write('WAVEfmt ',8);h.writeUInt32LE(16,16);h.writeUInt16LE(1,20);h.writeUInt16LE(1,22);h.writeUInt32LE(24000,24);h.writeUInt32LE(48000,28);h.writeUInt16LE(2,32);h.writeUInt16LE(16,34);h.write('data',36);h.writeUInt32LE(pcm.length,40);return Buffer.concat([h,pcm]);}
try{
 const deadline=Date.now()+180000;
 while(!tts.status().ready){if(tts.status().error)throw Error(tts.status().error);if(Date.now()>deadline)throw Error('ChatTTS startup timeout');await new Promise(r=>setTimeout(r,250));}
 mkdirSync('data/chattts-samples',{recursive:true});const report=[];
 for(const style of ['soft','bright','gentle']){
  const chunks=[];const result=await tts.synthesize('你好呀，我是小伴。今天辛苦了，慢慢说，我在听。',style,event=>chunks.push(Buffer.from(event.pcm,'base64')));
  assert.ok(chunks.length>0);assert.ok(result.seconds>1);writeFileSync(`data/chattts-samples/${style}.wav`,wav(Buffer.concat(chunks)));report.push({style,...result,id:undefined});
 }
 const punctuation=[];
 for(const text of ['你好呀，今天想聊点什么呢？','今天也辛苦了！我们慢慢聊。','你说“我在”，我会认真听。']){
  let chunks=0;const start=performance.now();const result=await tts.synthesize(text,'soft',()=>chunks++,AbortSignal.timeout(12000));assert.ok(chunks>0);punctuation.push({elapsedMs:Math.round(performance.now()-start),firstChunk:result.firstChunk});
 }
 console.log('Punctuation regression:',JSON.stringify(punctuation));
 const abort=new AbortController();let n=0;await assert.rejects(tts.synthesize('我会安静地陪着你，不着急，我们可以慢慢聊一会儿。','soft',()=>{n++;abort.abort();},abort.signal),/取消/);assert.equal(n,1);
 const recover=[];await tts.synthesize('我在听。','soft',e=>recover.push(e));assert.ok(recover.length);
 writeFileSync('data/chattts-samples/verification.json',JSON.stringify({device:tts.status().device,report,punctuation,cancellation:true,recovery:true},null,2));console.log(JSON.stringify({device:tts.status().device,report,punctuation,cancellation:true,recovery:true},null,2));
}finally{tts.close();}
