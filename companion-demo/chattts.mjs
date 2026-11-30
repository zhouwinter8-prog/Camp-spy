import {spawn} from 'node:child_process';
import {existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {randomUUID} from 'node:crypto';
import {speechDelivery} from './public/speech-expression.js';

export function createChatTTS(){
  const local=path=>fileURLToPath(new URL(path,import.meta.url));
  const python=process.env.CHATTTS_PYTHON||local('./vendor/chattts-runtime/Scripts/python.exe');
  let child,ready=false,loading=false,error='',device=null,buffer='',startupTimer;const jobs=new Map();
  const installed=()=>existsSync(python)&&existsSync(local('./models/chattts/manifest.json'))&&(!!process.env.CHATTTS_PYTHON||existsSync(local('./vendor/chattts-runtime/runtime-ready.json')));
  const status=()=>({installed:installed(),ready,loading,error,device,engine:'ChatTTS 0.2.5',local:true,styles:['soft','bright','gentle'],weightsLicense:'CC-BY-NC-4.0',codeLicense:'AGPL-3.0'});
  function fail(message){clearTimeout(startupTimer);ready=loading=false;error=message;for(const job of jobs.values()){job.cleanup();job.reject(Error(message));}jobs.clear();}
  function start(){
    if(child||!installed())return;loading=true;error='';buffer='';
    child=spawn(python,['-u',local('./scripts/chattts-worker.py')],{windowsHide:true,stdio:['pipe','pipe','pipe']});
    startupTimer=setTimeout(()=>{fail('ChatTTS 模型加载超时，请重启本地服务');child?.kill();},180000);
    child.stdin.on('error',()=>{});child.stderr.on('data',()=>{});child.stdout.setEncoding('utf8');
    child.stdout.on('data',chunk=>{buffer+=chunk;let end;while((end=buffer.indexOf('\n'))>=0){const line=buffer.slice(0,end);buffer=buffer.slice(end+1);let event;try{event=JSON.parse(line)}catch{continue}
      if(event.type==='ready'){clearTimeout(startupTimer);ready=true;loading=false;device=event.device;continue}
      if(event.type==='error'&&!event.id){fail(event.error);continue}
      const job=jobs.get(event.id);if(!job)continue;
      if(event.type==='audio')job.onAudio(event);
      else{jobs.delete(event.id);job.cleanup();event.type==='error'?job.reject(Error(event.error)):job.resolve(event);}
    }});
    child.on('error',()=>fail('无法启动 ChatTTS 本地服务'));child.on('close',()=>{child=null;fail('ChatTTS 本地服务已停止');});
  }
  function synthesize(text,style,onAudio,signal,expression='gentle'){
    if(!ready)return Promise.reject(Error('ChatTTS 模型尚未就绪'));
    if(jobs.size>=8)return Promise.reject(Error('ChatTTS 正忙，请稍后重试'));
    if(typeof text!=='string'||!text.trim()||text.length>180||/[\[\]]/.test(text))return Promise.reject(Error('语音文本须为 1–180 字，且不含控制标签'));
    return new Promise((resolve,reject)=>{
      const id=randomUUID();let timer;
      const cancel=()=>{if(!jobs.delete(id))return;child?.stdin.write(JSON.stringify({type:'cancel',id})+'\n');cleanup();reject(Error('语音合成已取消'));};
      const cleanup=()=>{clearTimeout(timer);signal?.removeEventListener('abort',cancel);};
      jobs.set(id,{onAudio,resolve,reject,cleanup});signal?.addEventListener('abort',cancel,{once:true});
      timer=setTimeout(cancel,90000);
      if(signal?.aborted){cancel();return}
      const delivery=speechDelivery(text,expression);
      child.stdin.write(JSON.stringify({type:'synthesize',id,text,style,expression:delivery.expression,speed:delivery.speed})+'\n');
    });
  }
  return{start,status,synthesize,close(){clearTimeout(startupTimer);child?.kill();}};
}
