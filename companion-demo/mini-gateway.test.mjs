import {DatabaseSync} from 'node:sqlite';import {createChatQuota,QUOTA_MESSAGE} from './chat-limits.mjs';
import {test} from 'node:test';import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,copyFileSync,readdirSync,readFileSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';import {spawn} from 'node:child_process';import {once} from 'node:events';import net from 'node:net';import http from 'node:http';
import {fileURLToPath} from 'node:url';
import {PRIVACY_VERSION} from './release-policy.mjs';
const root=new URL('.',import.meta.url);
test('isolated mini-program bearer sessions proxy cloud diary/goals and reject cross-account deletion',async()=>{
 const sandbox=mkdtempSync(fileURLToPath(new URL('./.mini-smoke-',root)));
 // Only first-party runtime source is copied: no developer data, credentials or models.
 for(const f of readdirSync(root))if(f.endsWith('.mjs'))copyFileSync(new URL(f,root),join(sandbox,f));
 copyFileSync(new URL('music-sources.json',root),join(sandbox,'music-sources.json'));
 for(const dir of ['scripts','public']){mkdirSync(join(sandbox,dir));for(const f of readdirSync(new URL(dir+'/',root)))if(/\.(mjs|js|html|css|py)$/.test(f))copyFileSync(new URL(dir+'/'+f,root),join(sandbox,dir,f));}
 mkdirSync(join(sandbox,'bramble-app','trial-dist'),{recursive:true});writeFileSync(join(sandbox,'bramble-app','trial-dist','index.html'),'<html><head></head><body></body></html>');
 const socket=net.createServer();socket.listen(0,'127.0.0.1');await once(socket,'listening');const port=socket.address().port;await new Promise(resolve=>socket.close(resolve));
 const modelRequests=[];const model=http.createServer(async(req,res)=>{let raw='';for await(const chunk of req)raw+=chunk;const input=JSON.parse(raw);modelRequests.push(input);res.writeHead(200,{'content-type':'text/event-stream'});res.end('data: '+JSON.stringify({choices:[{delta:{content:'网关链路测试回复'},finish_reason:'stop'}]})+'\n\ndata: [DONE]\n\n');});model.listen(0,'127.0.0.1');await once(model,'listening');const modelBase='http://127.0.0.1:'+model.address().port;
 const child=spawn(process.execPath,['scripts/trial-gateway.mjs'],{cwd:sandbox,windowsHide:true,env:{...process.env,TRIAL_GATEWAY_PORT:String(port),MINI_RELEASE_MODE:'false',MINI_ALLOW_INVITE_LOGIN:'true',WECHAT_APP_ID:'',WECHAT_APP_SECRET:'',CONVERSATION_SAFETY_ENABLED:'false',LLM_BASE_URL:modelBase,LLM_API_KEY:'test-no-external',DEEPSEEK_API_KEY:'',CHAT_DAILY_ROUNDS:'30'},stdio:['ignore','ignore','pipe','ipc']});
 let diagnostics='';child.stderr.on('data',b=>diagnostics+=b.toString());
 const base=`http://127.0.0.1:${port}`;
 try{
  let ready=false;for(let i=0;i<100;i++){try{if((await fetch(base+'/mini/me')).status===401){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,100));}assert.ok(ready,diagnostics);
  const users=JSON.parse(readFileSync(join(sandbox,'.trial','users.json')));
  const login=async i=>{const r=await fetch(base+'/mini/auth/invite',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({invitation:users[i].code,userId:users[1-i].id,policyVersion:PRIVACY_VERSION,privacyConsent:true,aiConsent:i===1,ageGroup:'adult'})});assert.equal(r.status,200);const s=await r.json();assert.equal(s.user.id,users[i].id);return s.token;};
  const [a,b]=await Promise.all([login(0),login(1)]);
  const call=async(token,path,method='GET',data)=>{const r=await fetch(base+path,{method,headers:{Authorization:`Bearer ${token}`,'content-type':'application/json'},...(data?{body:JSON.stringify(data)}:{})});return {status:r.status,data:await r.json()};};
  assert.equal((await call(a,'/api/v1/chat','POST',{conversation:'blocked',message:'do not send'})).status,403);
  assert.equal((await call(a,'/api/v1/chat?bypass=1','POST',{conversation:'blocked',message:'do not send'})).status,403);
  assert.equal((await fetch(base+'/trial-login',{method:'POST',headers:{Origin:'https://localhost.attacker.invalid'},body:'code=ignored'})).status,403);
  assert.equal((await(await fetch(base+'/mini/legal')).json()).publicReleaseReady,false);
  const diary=await call(a,'/api/v1/soul/diary','POST',{emotion:'calm',intensity:3,note:'Alice only',share:false});assert.equal(diary.status,201,diagnostics+'\n'+readdirSync(join(sandbox,'.trial')).filter(f=>f.startsWith('worker-')).map(f=>readFileSync(join(sandbox,'.trial',f),'utf8')).join('\n'));const id=diary.data.diary[0].id;
  assert.deepEqual((await call(b,'/api/v1/soul')).data.diary,[]);
  assert.equal((await call(b,'/api/v1/soul/diary/'+id,'DELETE')).status,404);
  assert.equal((await call(a,'/api/v1/soul')).data.diary[0].note,'Alice only');
  const goal=await call(b,'/api/v1/soul/goals','POST',{title:'Bob task',share:false});assert.equal(goal.status,201);assert.deepEqual((await call(a,'/api/v1/soul')).data.goals,[]);
  const completed=await call(b,'/api/v1/soul/goals/'+goal.data.goals[0].id,'PATCH',{completed:true});assert.equal(completed.data.goals[0].completed,true);
  assert.equal((await call(b,'/api/v1/chat','POST',{message:'字'.repeat(1001)})).status,400);
  const conversation='mini_test_001';const text='测试中文请求体完整传递';
  const chat=await fetch(base+'/api/chat',{method:'POST',headers:{Authorization:'Bearer '+b,'content-type':'application/json'},body:JSON.stringify({conversation,message:text,images:[],agent:'main',mode:'listen'})});
  assert.equal(chat.status,200,await (async()=>chat.status===200?'':chat.text())());const stream=await chat.text();assert.match(stream,/event: delta/);assert.match(stream,/网关链路测试回复/);assert.match(stream,/event: done/);assert.doesNotMatch(stream,/event: safety/);
  assert.ok(modelRequests.some(r=>r.messages.some(m=>m.role==='user'&&m.content===text)));
  const riskChat=await fetch(base+'/api/chat',{method:'POST',headers:{Authorization:'Bearer '+b,'content-type':'application/json'},body:JSON.stringify({conversation:'warning_off_test',message:'我现在准备自杀，工具就在手边。',images:[],mode:'listen'})});assert.equal(riskChat.status,200);const riskStream=await riskChat.text();assert.match(riskStream,/网关链路测试回复/);assert.doesNotMatch(riskStream,/event: safety|event: crisis|紧急服务/);
  const history=await call(b,'/api/v1/history','POST',{conversation});assert.equal(history.status,200);assert.equal(history.data[0].content,text);assert.equal(history.data[1].content,'网关链路测试回复');assert.deepEqual((await call(a,'/api/history','POST',{conversation})).data,[]);
  for(const invalid of ['../escape','a/b','x'.repeat(81),'has space'])assert.equal((await call(b,'/api/history','POST',{conversation:invalid})).status,400);
  const budgetDb=new DatabaseSync(join(sandbox,'.trial','users',users[1].id,'companion.sqlite'));
  try{const quota=createChatQuota(budgetDb,{daily:30});for(let i=0;i<30;i++)quota.reserve();}finally{budgetDb.close();}
  const blocked=await call(b,'/api/v1/chat','POST',{message:'今天过得怎么样',conversation:'limit-test'});assert.equal(blocked.status,429);assert.equal(blocked.data.error,QUOTA_MESSAGE);
  assert.equal((await call(b,'/api/v1/soul/goals','POST',{title:'Quota does not block goals'})).status,201);
  await call(a,'/mini/withdraw','POST',{});assert.equal((await fetch(base+'/mini/me',{headers:{Authorization:'Bearer '+a}})).status,401);
 }finally{
  if(child.connected){child.send('shutdown');await Promise.race([once(child,'exit'),new Promise(r=>setTimeout(r,5000))]);}if(child.exitCode===null)child.kill();
  model.closeAllConnections();await new Promise(resolve=>model.close(resolve));
  await new Promise(r=>setTimeout(r,300));assert.ok(sandbox.startsWith(fileURLToPath(root)+'.mini-smoke-'));rmSync(sandbox,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
});
