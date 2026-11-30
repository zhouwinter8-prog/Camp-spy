import {createVoiceService} from './voice.mjs';
import {existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {normalizeEmotion} from './emotion-tags.mjs';
export function createEmotionVoiceService({fallback=createVoiceService(),recognizer}={}){
 const path=p=>fileURLToPath(new URL(p,import.meta.url));
 const sense=recognizer||createVoiceService({python:path('./vendor/sensevoice-runtime/Scripts/python.exe'),worker:path('./scripts/sensevoice-worker.py'),modelName:'SenseVoiceSmall · 本地声音情绪',available:()=>existsSync(path('./models/sensevoice-small/manifest.json'))&&existsSync(path('./vendor/sensevoice-runtime/Lib/site-packages/funasr')),requestTimeout:15000,startupTimeout:120000});
 let busy=false;
 return {
 start(){fallback.start();if(process.env.VOICE_EMOTION!=='off')sense.start();},
 status(){const s=sense.status(),f=fallback.status();return {...(s.ready?s:f),busy:!!(busy||s.busy||f.busy),emotion:{ready:s.ready,model:'SenseVoiceSmall',loading:s.loading,error:s.error},fallback:'Whisper base'};},
 async transcribe(audio,signal){
  if(busy)throw Error('正在识别上一段语音，请稍后重试。');busy=true;
  try{
   if(sense.status().ready){try{const result=await sense.transcribe(audio,signal);return {...result,emotion:normalizeEmotion(result.emotion)};}catch(error){if(signal?.aborted)throw error;}}
   return {...await fallback.transcribe(audio,signal),emotion:null};
  }finally{busy=false;}
 },close(){sense.close();fallback.close();}
 };
}
