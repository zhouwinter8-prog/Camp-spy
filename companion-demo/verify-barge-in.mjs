import{spawn}from'node:child_process';import{readFileSync}from'node:fs';import assert from'node:assert/strict';
const child=spawn('python',['-u','scripts/pipecat-live-worker.py'],{windowsHide:true,stdio:['pipe','pipe','pipe']});
const speech=readFileSync('data/voice-smoke-pcm16.raw'),echo=Buffer.from(speech);for(let i=0;i<echo.length;i+=2)echo.writeInt16LE(Math.round(echo.readInt16LE(i)*.06),i);
let buffer='',started=0,stage='boot',stopped=false;
const send=async pcm=>{for(let i=0;i<pcm.length&&!stopped;i+=1024){const frame=Buffer.alloc(1024);pcm.copy(frame,0,i,i+1024);child.stdin.write(JSON.stringify({type:'audio',audio:frame.toString('base64')})+'\n');await new Promise(r=>setTimeout(r,32));}};
const completed=new Promise((resolve,reject)=>{
 const timer=setTimeout(()=>reject(Error('playback guard timed out')),30000);child.stderr.on('data',()=>{});child.stdin.on('error',()=>{});child.on('error',reject);
 child.stdout.on('data',data=>{buffer+=data;let end;while((end=buffer.indexOf('\n'))>=0){let e;try{e=JSON.parse(buffer.slice(0,end));}catch{}buffer=buffer.slice(end+1);if(!e)continue;
  if(e.type==='ready')void(async()=>{child.stdin.write('{"type":"playback","active":true}\n');stage='echo';await send(Buffer.concat([Buffer.alloc(16000),echo,Buffer.alloc(32000)]));assert.equal(started,0,'low-level playback echo must not interrupt');stage='user';await send(Buffer.concat([speech,Buffer.alloc(64000)]));})().catch(reject);
  if(e.type==='speech-start'){started++;if(stage!=='user')reject(Error('false interruption'));}
  if(e.type==='turn'){clearTimeout(timer);resolve();}
  if(e.type==='error')reject(Error(e.error));
 }});
});
try{await completed;assert.equal(started,1);console.log('PASS real Silero pipeline: attenuated playback ignored, sustained full-level speech interrupts once');}finally{stopped=true;child.kill();}
