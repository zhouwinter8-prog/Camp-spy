import {spawn} from 'node:child_process';
import {existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {randomUUID} from 'node:crypto';
import {speechDelivery} from './public/speech-expression.js';

export function createCosyVoice(){
  const local=path=>fileURLToPath(new URL(path,import.meta.url));
  const python=process.env.COSYVOICE_PYTHON||local('./vendor/cosyvoice-env/Scripts/python.exe');
  const model=local('./models/cosyvoice/CosyVoice-300M-SFT');
  let child,ready=false,loading=false,error='',device=null,buffer='',startupTimer;const jobs=new Map();
  const installed=()=>existsSync(python)&&existsSync(local('./vendor/cosyvoice-env/runtime-ready.json'))&&existsSync(model+'/cosyvoice.yaml');
  const status=()=>({installed:installed(),ready,loading,error,device,engine:'CosyVoice-300M-SFT 中文女',speaker:'中文女',local:true,streaming:true,weightsLicense:'模型卡许可',codeLicense:'Apache-2.0'});
  function fail(message){clearTimeout(startupTimer);ready=loading=false;error=message;for(const job of jobs.values()){job.cleanup();job.reject(Error(message));}jobs.clear();}
  function start(){
    if(child||!installed())return;loading=true;error='';buffer='';
    child=spawn(python,['-u',local('./scripts/cosyvoice-worker.py')],{windowsHide:true,stdio:['pipe','pipe','pipe'],env:{...process.env,COSYVOICE_SOURCE:local('./vendor/CosyVoice'),COSYVOICE_MODEL:model}});
    startupTimer=setTimeout(()=>{fail('CosyVoice 模型加载超时，请重启本地服务');child?.kill();},240000);
    child.stdin.on('error',()=>{});child.stderr.on('data',()=>{});child.stdout.setEncoding('utf8');
    child.stdout.on('data',chunk=>{buffer+=chunk;let end;while((end=buffer.indexOf('\n'))>=0){const line=buffer.slice(0,end);buffer=buffer.slice(end+1);let event;try{event=JSON.parse(line)}catch{continue}
      if(event.type==='ready'){clearTimeout(startupTimer);ready=true;loading=false;device=event.device;continue}
      if(event.type==='error'&&!event.id){fail(event.error);continue}
      const job=jobs.get(event.id);if(!job)continue;
      if(event.type==='audio')job.onAudio(event);
      else{jobs.delete(event.id);job.cleanup();event.type==='error'?job.reject(Error(event.error)):job.resolve(event);}
    }});
    child.on('error',()=>fail('无法启动 CosyVoice 本地服务'));child.on('close',()=>{child=null;fail('CosyVoice 本地服务已停止');});
  }
  function synthesize(text,onAudio,signal,expression='gentle'){
    if(!ready)return Promise.reject(Error('CosyVoice 模型尚未就绪'));
    if(jobs.size>=2)return Promise.reject(Error('CosyVoice 正忙，请稍后重试'));
    if(typeof text!=='string'||!text.trim()||text.length>180||/[\[\]]/.test(text))return Promise.reject(Error('语音文本须为 1–180 字，且不含控制标签'));
    return new Promise((resolve,reject)=>{
      const id=randomUUID();let timer;
      const cancel=()=>{if(!jobs.delete(id))return;child?.stdin.write(JSON.stringify({type:'cancel',id})+'\n');cleanup();reject(Error('语音合成已取消'));};
      const cleanup=()=>{clearTimeout(timer);signal?.removeEventListener('abort',cancel);};
      jobs.set(id,{onAudio,resolve,reject,cleanup});signal?.addEventListener('abort',cancel,{once:true});timer=setTimeout(cancel,90000);
      if(signal?.aborted){cancel();return}
      const delivery=speechDelivery(text,expression);
      child.stdin.write(JSON.stringify({type:'synthesize',id,text,expression:delivery.expression,speed:delivery.speed})+'\n');
    });
  }
  return{start,status,synthesize,close(){clearTimeout(startupTimer);child?.kill();}};
}
