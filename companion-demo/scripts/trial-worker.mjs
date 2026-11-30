import {spawn} from 'node:child_process';
import {createWriteStream} from 'node:fs';
import {resolve} from 'node:path';
import {randomBytes,randomInt} from 'node:crypto';
const workers=new Map();
const requestedLimit=Number(process.env.TRIAL_MAX_WORKERS||5);
const maxWorkers=Number.isInteger(requestedLimit)?Math.max(1,Math.min(5,requestedLimit)):2;
export async function workerFor(user){
  if(workers.has(user.id)){if((workers.get(user.id).modelAllowed!==!!user.modelAllowed||workers.get(user.id).ageGroup!==(user.ageGroup||'adult'))){await stopUserWorker(user.id);return workerFor(user);}return workers.get(user.id).ready;}
  if(workers.size>=maxWorkers)throw new Error('测试服务已达并发上限，请稍后再试');
  const port=randomInt(20000,55000);
  const key=randomBytes(32).toString('hex');
  const child=spawn(process.execPath,['--env-file-if-exists=.env','scripts/trial-api.mjs'],{cwd:process.cwd(),windowsHide:true,env:{...process.env,...(!user.modelAllowed?{LLM_API_KEY:'',DEEPSEEK_API_KEY:''}:{}),TRIAL_USER_ID:user.id,COMPANION_AGE_GROUP:user.ageGroup||'adult',TRIAL_USER_PORT:String(port),TRIAL_WORKER_KEY:key},stdio:['ignore','pipe','pipe']});
  const output=createWriteStream(`.trial/worker-${user.id}.log`,{flags:'a'});child.stdout.pipe(output);child.stderr.pipe(output);
  const worker={port,child,ready:null,modelAllowed:!!user.modelAllowed,ageGroup:user.ageGroup||'adult'};workers.set(user.id,worker);
  child.on('exit',()=>{if(workers.get(user.id)===worker)workers.delete(user.id);output.end();});
  child.on('error',()=>workers.delete(user.id));
  worker.ready=(async()=>{const deadline=Date.now()+20000;while(Date.now()<deadline){if(child.exitCode!==null)throw new Error('用户服务启动失败');try{const r=await fetch(`http://127.0.0.1:${port}/api/status`,{headers:{'X-Trial-Worker-Key':key}});if(r.ok)return {port,key};}catch{}await new Promise(r=>setTimeout(r,200));}child.kill();throw new Error('用户服务启动超时');})();
  return worker.ready;
}
export function stopWorkers(){for(const w of workers.values())w.child.kill();}
export async function stopUserWorker(id){const w=workers.get(id);if(!w)return;await new Promise(resolve=>{const timer=setTimeout(resolve,5000);w.child.once('exit',()=>{clearTimeout(timer);resolve();});w.child.kill();});}
