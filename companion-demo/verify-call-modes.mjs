import{spawn}from'node:child_process';import{readFileSync}from'node:fs';import assert from'node:assert/strict';
const child=spawn('python',['-u','scripts/pipecat-live-worker.py'],{windowsHide:true,stdio:['pipe','pipe','pipe']});
let buffer='',starts=0,stage='boot',stopped=false;const speech=readFileSync('data/voice-smoke-pcm16.raw');
const control=data=>child.stdin.write(JSON.stringify(data)+'\n');
const feed=async pcm=>{for(let i=0;i<pcm.length&&!stopped;i+=1024){const frame=Buffer.alloc(1024);pcm.copy(frame,0,i,i+1024);control({type:'audio',audio:frame.toString('base64')});await new Promise(r=>setTimeout(r,32));}};
let timer;
const done=new Promise((resolve,reject)=>{
 timer=setTimeout(()=>reject(Error('live profile change timed out')),30000);child.stderr.on('data',()=>{});child.stdin.on('error',()=>{});child.on('error',reject);
 child.stdout.on('data',data=>{buffer+=data;let end;while((end=buffer.indexOf('\n'))>=0){let e;try{e=JSON.parse(buffer.slice(0,end))}catch{}buffer=buffer.slice(end+1);if(!e)continue;
  if(e.type==='ready')void(async()=>{stage='manual';control({type:'interruption-profile',profile:'manual'});control({type:'playback',active:true});await feed(Buffer.concat([speech,Buffer.alloc(32000)]));assert.equal(starts,0,'manual playback must not be cut off by microphone speech');stage='force';control({type:'force-listen'});await feed(Buffer.concat([speech,Buffer.alloc(64000)]));})().catch(reject);
  if(e.type==='speech-start'){starts++;if(stage!=='force')reject(Error('unexpected automatic cutoff'));}
  if(e.type==='turn')resolve();if(e.type==='error')reject(Error(e.error));
 }});
});
try{await done;assert.equal(starts,1);console.log('PASS actual Pipecat: live manual mode prevents automatic cutoff; manual interruption restores listening');}finally{clearTimeout(timer);stopped=true;child.kill();}
