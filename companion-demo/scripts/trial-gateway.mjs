import {explicitMinorAge} from '../youth-protection.mjs';
import http from 'node:http';
import {randomBytes, timingSafeEqual} from 'node:crypto';
import {readFileSync, writeFileSync, mkdirSync, existsSync, statSync, createReadStream} from 'node:fs';
import {resolve, extname, sep} from 'node:path';
import {matchUser, readUsers} from './trial-users.mjs';
import {workerFor, stopWorkers,stopUserWorker} from './trial-worker.mjs';
import {createMiniAuth} from '../mini-auth.mjs';
import {legalNotice,validateAgreement,PRIVACY_VERSION,createLimiter} from '../release-policy.mjs';

// Bind only locally; expose this authenticated gateway through the tunnel.
mkdirSync('.trial', {recursive:true});
const sessions=new Map(); const failures=new Map();
const miniAuth=createMiniAuth({path:'.trial/mini-auth.sqlite',users:readUsers,matchInvite:matchUser});
const staticRoot=resolve('bramble-app/trial-dist');
const requestLimiter=createLimiter({limit:90});
const chatUsers=new Set();
const identity=req=>{if(req.headers.authorization)return miniAuth.identify(req.headers.authorization);const token=String(req.headers.cookie||'').match(/(?:^|;\s*)xiaoj_trial=([^;]+)/)?.[1];const session=sessions.get(token);return session?.expires>Date.now()?readUsers().find(u=>u.enabled&&u.id===session.userId):null;};
const login=`<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>小棘邀请测试</title><main style="max-width:420px;margin:12vh auto;font:18px system-ui;padding:24px"><h1>🦔 小棘邀请测试</h1><p>每人使用独立邀请码。聊天与记忆按账号隔离；当前开放文字试用。</p><form method="post" action="/trial-login"><input type="hidden" name="policyVersion" value="${PRIVACY_VERSION}"><p><select name="ageGroup"><option value="unknown">请选择年龄段</option><option value="adult">成年人（开发联调自报）</option><option value="minor">未成年人（保护流程未完成）</option></select></p><p><label><input type="checkbox" name="privacyConsent">我已阅读并同意下方测试数据说明</label></p><p><label><input type="checkbox" name="aiConsent">单独同意将相关聊天和记忆交给已配置模型服务处理（可不选）</label></p><input name="code" type="password" placeholder="请输入邀请口令" required style="padding:12px"><button style="padding:12px">进入小棘</button></form><p>${legalNotice().notice}</p></main>`;
const handle=async(req,res)=>{
  const route=new URL(req.url,'http://localhost').pathname;
  res.setHeader('Cache-Control','no-store');
  res.setHeader('X-Content-Type-Options','nosniff');res.setHeader('Referrer-Policy','no-referrer');
  res.setHeader('X-Frame-Options','DENY');res.setHeader('Content-Security-Policy',"frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'self'");
  res.setHeader('Permissions-Policy','microphone=(), camera=(), geolocation=()');
  if(route==='/mini/legal'){res.writeHead(200,{'content-type':'application/json;charset=utf-8'});return res.end(JSON.stringify(legalNotice()));}
  if(process.env.MINI_RELEASE_MODE==='true'&&(/^\/mini\/auth\//.test(route)||route==='/trial-login'||/^\/api\/(?:v1\/)?chat$/.test(route))){res.writeHead(503,{'content-type':'application/json;charset=utf-8'});return res.end(JSON.stringify({error:'上线前检查尚未完成，暂不开放公众服务'}));}
  if(!req.headers.authorization&&req.headers.origin&&req.method!=='GET'&&!route.startsWith('/mini/auth/')){
    let sameOrigin=false;try{sameOrigin=new URL(req.headers.origin).host===req.headers.host;}catch{}
    if(!sameOrigin){res.writeHead(403);return res.end('不允许跨站操作');}
  }
  if(route==='/mini/auth/wechat'||route==='/mini/auth/invite'){
    if(req.method!=='POST'){res.writeHead(405);return res.end();}
    const ip=req.socket.remoteAddress;const failure=failures.get(ip);
    if(failure?.until>Date.now()&&failure.count>=10){res.writeHead(429);return res.end(JSON.stringify({error:'登录过于频繁，请稍后重试'}));}
    try{
      let raw='';for await(const chunk of req){raw+=chunk;if(Buffer.byteLength(raw)>4096)throw Object.assign(new Error('登录请求过大'),{status:413});}
      let input;try{input=JSON.parse(raw);}catch{throw Object.assign(new Error('登录请求格式错误'),{status:400});}
      const result=route.endsWith('/wechat')?await miniAuth.wechat(input):miniAuth.invite(input);
      if(!result.aiConsent)await stopUserWorker(result.user.id);
      res.writeHead(200,{'content-type':'application/json;charset=utf-8'});return res.end(JSON.stringify(result));
    }catch(error){failures.set(ip,{count:(failure?.until>Date.now()?failure.count:0)+1,until:Date.now()+600000});res.writeHead(error.status||500,{'content-type':'application/json;charset=utf-8'});return res.end(JSON.stringify({error:error.status?error.message:'登录失败'}));}
  }
  if(route==='/trial-login' && req.method==='POST'){
    if(miniAuth.youth.configured()){res.writeHead(403,{'content-type':'application/json;charset=utf-8'});return res.end(JSON.stringify({error:'请使用已核验的微信账号登录'}));}
    const ip=req.socket.remoteAddress; const fail=failures.get(ip);
    if(fail?.until>Date.now() && fail.count>=10){res.writeHead(429);return res.end('请稍后重试');}
    let body='';for await(const chunk of req){body+=chunk;if(body.length>2048){res.writeHead(413);return res.end();}}
    const fields=new URLSearchParams(body);
    let agreement;try{agreement=validateAgreement({policyVersion:fields.get('policyVersion'),privacyConsent:fields.get('privacyConsent')==='on',ageGroup:fields.get('ageGroup'),aiConsent:fields.get('aiConsent')==='on'});}catch(error){res.writeHead(error.status,{'content-type':'text/plain;charset=utf-8'});return res.end(error.message);}
    const user=matchUser(fields.get('code')||'');
    if(!user){failures.set(ip,{count:(fail?.until>Date.now()?fail.count:0)+1,until:Date.now()+600000});res.writeHead(401,{'content-type':'text/html;charset=utf-8'});return res.end(login);}
    miniAuth.recordAgreement(user.id,agreement);if(!agreement.ai)await stopUserWorker(user.id);
    const token=randomBytes(32).toString('hex');sessions.set(token,{userId:user.id,expires:Date.now()+8*3600000});
    res.writeHead(303,{'Set-Cookie':`xiaoj_trial=${token}; HttpOnly; SameSite=Lax; Secure; Path=/; Max-Age=28800`,Location:'/'});return res.end();
  }
  const user=identity(req);
  if(!user){res.writeHead(401,{'content-type':'text/html;charset=utf-8'});return res.end(login);}
  if(!requestLimiter.take(user.id)){res.writeHead(429,{'content-type':'application/json;charset=utf-8','Retry-After':'60'});return res.end(JSON.stringify({error:'操作过于频繁，请稍后再试'}));}
  if(route==='/mini/withdraw'&&req.method==='POST'){miniAuth.withdraw(user.id);for(const [token,s]of sessions)if(s.userId===user.id)sessions.delete(token);await stopUserWorker(user.id);res.writeHead(200,{'content-type':'application/json'});return res.end('{"ok":true}');}
  if(route.startsWith('/mini/youth')||route.startsWith('/mini/guardian/')){
    try{
      const youth=miniAuth.youth;let result;
      if(route==='/mini/youth/status'&&req.method==='GET')result=youth.status(user.id);
      else if(route==='/mini/youth/heartbeat'&&req.method==='POST'){result=youth.tick(user.id);if(result.chatBlocked)await stopUserWorker(user.id);}
      else if(route==='/mini/youth/link-code'&&req.method==='POST')result=youth.issueCode(user.id);
      else if(route==='/mini/guardian/children'&&req.method==='GET')result=youth.children(user.id);
      else if(route==='/mini/guardian/alerts'&&req.method==='GET')result=youth.alerts(user.id);
      else if(['/mini/guardian/approve','/mini/guardian/revoke','/mini/guardian/limits'].includes(route)&&req.method==='POST'){
        let raw='';for await(const chunk of req){raw+=chunk;if(Buffer.byteLength(raw)>12000)throw Object.assign(new Error('请求过大'),{status:413});}const input=JSON.parse(raw);
        result=route.endsWith('/approve')?youth.approve(user.id,input):route.endsWith('/limits')?youth.setLimits(user.id,input.childId,input):youth.revoke(user.id,input.childId);
        await stopUserWorker(result.childId||input.childId);
      }else throw Object.assign(new Error('接口不存在'),{status:404});
      res.writeHead(200,{'content-type':'application/json;charset=utf-8'});return res.end(JSON.stringify(result));
    }catch(e){res.writeHead(e.status||400,{'content-type':'application/json;charset=utf-8'});return res.end(JSON.stringify({error:e.status?e.message:'请求格式错误'}));}
  }
  if(route==='/mini/me'){res.writeHead(200,{'content-type':'application/json;charset=utf-8'});return res.end(JSON.stringify({id:user.id,label:user.label}));}
  if(route==='/mini/logout'&&req.method==='POST'){miniAuth.revoke(req.headers.authorization);res.writeHead(200,{'content-type':'application/json'});return res.end('{"ok":true}');}
  if(route==='/trial-logout' && req.method==='POST'){
    const token=String(req.headers.cookie||'').match(/(?:^|;\s*)xiaoj_trial=([^;]+)/)?.[1];sessions.delete(token);
    res.writeHead(303,{'Set-Cookie':'xiaoj_trial=; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=0',Location:'/'});return res.end();
  }
  if(route==='/trial-me'){res.writeHead(200,{'content-type':'application/json'});return res.end(JSON.stringify({id:user.id,label:user.label,voice:false}));}
  const api=route.startsWith('/api/');
  if(!api){
    if(!['GET','HEAD'].includes(req.method)){res.writeHead(405);return res.end();}
    let pathname;try{pathname=decodeURIComponent(new URL(req.url,'http://localhost').pathname);}catch{res.writeHead(400);return res.end();}
    let file=resolve(staticRoot,'.'+pathname);
    if(file!==staticRoot&&!file.startsWith(staticRoot+sep)){res.writeHead(403);return res.end();}
    if(!existsSync(file)||!statSync(file).isFile()){
      if(extname(pathname)){res.writeHead(404);return res.end();}
      file=resolve(staticRoot,'index.html');
    }
    if(!existsSync(file)){res.writeHead(503);return res.end('请先构建测试前端');}
    const mime={'.html':'text/html;charset=utf-8','.js':'text/javascript;charset=utf-8','.css':'text/css;charset=utf-8','.json':'application/json','.png':'image/png','.svg':'image/svg+xml','.wasm':'application/wasm','.ico':'image/x-icon','.woff2':'font/woff2'};
    res.writeHead(200,{'Content-Type':mime[extname(file)]||'application/octet-stream','X-Content-Type-Options':'nosniff'});
    if(req.method==='HEAD')return res.end();
    if(extname(file)==='.html')return res.end(readFileSync(file,'utf8').replace('<head>',`<head><script>globalThis.__TRIAL_USER_ID__=${JSON.stringify(user.id)};globalThis.__TRIAL_TEXT_ONLY__=true;window.addEventListener('focus',async()=>{try{const r=await fetch('/trial-me');if(!r.ok||(await r.json()).id!==globalThis.__TRIAL_USER_ID__)location.reload();}catch{}});</script>`).replace('<body>', '<body><form method="post" action="/trial-logout" style="position:fixed;right:8px;top:8px;z-index:99999"><button style="padding:6px 10px;border:1px solid #aaa;border-radius:12px;background:white;color:#355b45">退出账号</button></form>'));
    return createReadStream(file).pipe(res);
  }
  if(req.headers['x-trial-user'] && req.headers['x-trial-user']!==user.id){res.writeHead(409,{'content-type':'application/json'});return res.end(JSON.stringify({error:'账号已切换，请刷新页面'}));}
  const isChat=/^\/api\/(?:v1\/)?chat$/.test(route);
  let chatBody=null,youthDeadline=null;
  try{
    if(isChat){let raw='';for await(const chunk of req){raw+=chunk;if(Buffer.byteLength(raw)>65536)throw Object.assign(new Error('消息过大'),{status:413});}const input=JSON.parse(raw);
      if(explicitMinorAge(input.message)){miniAuth.youth.suspect(user.id);await stopUserWorker(user.id);}
      youthDeadline=miniAuth.youth.tick(user.id,{chat:true}).deadlineMs;chatBody=Buffer.from(raw);
    }
    miniAuth.youth.guard(user.id);
  }catch(e){res.writeHead(e.status||400,{'content-type':'application/json;charset=utf-8'});return res.end(JSON.stringify({error:e.status?e.message:'消息格式错误'}));}

  if(isChat&&!miniAuth.modelAllowed(user.id)){res.writeHead(403,{'content-type':'application/json;charset=utf-8'});return res.end(JSON.stringify({error:'尚未同意模型处理，请在登录时单独选择；日记和目标仍可使用'}));}
  if(isChat){
    if(chatUsers.has(user.id)||chatUsers.size>=3){res.writeHead(429,{'content-type':'application/json;charset=utf-8','Retry-After':'10'});return res.end(JSON.stringify({error:'正在回复，请稍后再试'}));}
    chatUsers.add(user.id);res.once('close',()=>chatUsers.delete(user.id));
  }
  let worker;try{worker=await workerFor({...user,ageGroup:miniAuth.youth.state(user.id),modelAllowed:process.env.MINI_RELEASE_MODE!=='true'&&miniAuth.modelAllowed(user.id)});}catch{res.writeHead(503,{'content-type':'application/json'});return res.end(JSON.stringify({error:'测试服务暂不可用，请稍后重试'}));}
  const userPort=worker.port;
  const headers={...req.headers,host:`127.0.0.1:${userPort}`,'x-trial-worker-key':worker.key};
  delete headers.origin;delete headers.cookie;delete headers.authorization;
  const upstream=http.request({hostname:'127.0.0.1',port:userPort,path:req.url,method:req.method,headers},r=>{res.writeHead(r.statusCode,r.headers);if(isChat&&miniAuth.youth.state(user.id)!=='adult'){let pending='';r.setEncoding('utf8');r.on('data',chunk=>{pending=(pending+chunk).slice(-32768);const frames=pending.split('\n\n');pending=frames.pop();for(const frame of frames){if(frame.startsWith('event: safety\n')){try{const d=JSON.parse(frame.split('\ndata: ')[1]);if(d.immediate)miniAuth.youth.queueAlert(user.id,'safety');}catch{}}}});}r.pipe(res);});
  const youthTimer=youthDeadline?setTimeout(()=>{upstream.destroy();res.destroy();void stopUserWorker(user.id);},Math.max(0,youthDeadline-Date.now())):null;res.once('close',()=>clearTimeout(youthTimer));
  upstream.on('error',()=>{if(!res.headersSent)res.writeHead(502);res.end('测试服务尚未就绪，请稍后重试');});res.on('close',()=>upstream.destroy());if(chatBody)upstream.end(chatBody);else req.pipe(upstream);
};
const server=http.createServer((req,res)=>{handle(req,res).catch(()=>{if(res.destroyed)return;if(!res.headersSent)res.writeHead(400,{'content-type':'application/json;charset=utf-8'});res.end(JSON.stringify({error:'请求无效或连接已中断'}));});});
server.requestTimeout=15000;server.headersTimeout=10000;server.keepAliveTimeout=5000;server.maxHeadersCount=50;
server.on('upgrade',(req,socket)=>{socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n');});
process.on('SIGTERM',()=>{stopWorkers();process.exit();});
process.on('SIGINT',()=>{stopWorkers();process.exit();});
process.on('message',message=>{if(message==='shutdown'){stopWorkers();miniAuth.close();server.close(()=>process.exit());}});
const gatewayPort=Number(process.env.TRIAL_GATEWAY_PORT||3020);
server.listen(gatewayPort,'127.0.0.1',()=>console.log(`Trial gateway listening on 127.0.0.1:${gatewayPort}; invitations stored in .trial/users.json`));
