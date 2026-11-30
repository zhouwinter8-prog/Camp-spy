import {createVoiceService} from './voice.mjs';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {normalizeEmotion} from './emotion-tags.mjs';
const path=p=>fileURLToPath(new URL(p,import.meta.url));
const service=createVoiceService({python:path('./vendor/sensevoice-runtime/Scripts/python.exe'),worker:path('./scripts/sensevoice-worker.py'),available:()=>true,startupTimeout:120000,requestTimeout:30000});
try{
 service.start();const until=Date.now()+120000;
 while(!service.status().ready){if(service.status().error)throw Error(service.status().error);if(Date.now()>until)throw Error('boot timeout');await new Promise(r=>setTimeout(r,200));}
 const audio=await readFile(path('./models/sensevoice-small/example/zh.mp3'));
 const results=[];
 for(let i=0;i<2;i++){
  const start=performance.now(),result=await service.transcribe(audio);
  assert.ok(result.text.trim());assert.ok(normalizeEmotion(result.emotion));
  results.push({text:result.text,emotion:normalizeEmotion(result.emotion),duration:result.duration,elapsedMs:Math.round(performance.now()-start)});
 }
 await mkdir(path('./data/evaluations/'),{recursive:true});
 await writeFile(path('./data/evaluations/sensevoice.json'),JSON.stringify({sample:'Official iic/SenseVoiceSmall example/zh.mp3; no user audio',device:'CPU, 4 threads',results},null,2));
 console.log(JSON.stringify(results));
}finally{service.close();}
