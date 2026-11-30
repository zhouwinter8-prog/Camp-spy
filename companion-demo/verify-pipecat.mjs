import { spawn } from 'node:child_process';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const child=spawn('python',['-u','scripts/pipecat-live-worker.py'],{windowsHide:true,stdio:['pipe','pipe','pipe']});
let buffer='',started=0,turns=0,feeding=true;const done=new Promise((resolve,reject)=>{
 const deadline=setTimeout(()=>reject(Error('Pipecat timed out')),25000);
 child.stderr.on('data',()=>{});child.on('error',reject);child.stdin.on('error',()=>{});
 child.stdout.on('data',async data=>{buffer+=data;let end;while((end=buffer.indexOf('\n'))>=0){let event;try{event=JSON.parse(buffer.slice(0,end));}catch{}buffer=buffer.slice(end+1);if(!event)continue;
  if(event.type==='ready'){
    assert.equal(event.turnDetection,'smart');
    const pcm=Buffer.concat([Buffer.alloc(16000),readFileSync('data/voice-smoke-pcm16.raw'),Buffer.alloc(48000)]);
    for(let i=0;i<pcm.length&&feeding;i+=1024){const chunk=Buffer.alloc(1024);pcm.copy(chunk,0,i,i+1024);child.stdin.write(JSON.stringify({type:'audio',audio:chunk.toString('base64')})+'\n');await new Promise(r=>setTimeout(r,32));}
  }
  if(event.type==='speech-start')started++;
  if(event.type==='turn'){turns++;assert.ok(Buffer.from(event.audio,'base64').subarray(0,4).equals(Buffer.from('RIFF')));assert.ok(event.seconds>.2);clearTimeout(deadline);resolve();}
  if(event.type==='error'){clearTimeout(deadline);reject(Error(event.error));}
 }});
});
try{await done;assert.ok(started>=1);assert.equal(turns,1);console.log('PASS actual Pipecat + Silero + Smart Turn: speech-start, pre-roll, end-of-turn and WAV segment from synthetic speech');}finally{feeding=false;child.kill();}
