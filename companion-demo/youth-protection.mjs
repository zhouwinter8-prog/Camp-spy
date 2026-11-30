import {createHmac,timingSafeEqual,randomBytes,createHash} from 'node:crypto';
export const YOUTH_VERSION='youth-protection-20261124-v1';
const minors=new Set(['under14','minor14']);
const fail=(message,status=403)=>Object.assign(new Error(message),{status});
const hash=v=>createHash('sha256').update(v).digest('hex');
export function verifyYouthProof(ticket,{key,subject,purpose,now=Date.now(),audience}){
 if(!key||key.length<32)throw fail('年龄与监护核验服务尚未配置',503);
 if(typeof ticket!=='string'||ticket.length>8192)throw fail('需要有效的核验凭据');
 const [body,signature,...extra]=ticket.split('.');if(extra.length||!body||!signature)throw fail('核验凭据格式错误');
 const expected=createHmac('sha256',key).update(body).digest();const actual=Buffer.from(signature,'base64url');
 if(actual.length!==expected.length||!timingSafeEqual(actual,expected))throw fail('核验凭据签名无效');
 let proof;try{proof=JSON.parse(Buffer.from(body,'base64url').toString());}catch{throw fail('核验凭据格式错误');}
 if(proof.subject!==subject||proof.purpose!==purpose||proof.audience!==audience||typeof proof.jti!=='string'||proof.jti.length<16||proof.jti.length>128||!Number.isSafeInteger(proof.expiresAt)||proof.expiresAt<=now||proof.expiresAt>now+10*60000||proof.verified!==true)throw fail('核验凭据过期或不属于当前账号');
 return proof;
}
export function createYouthProtection(db,{enabled=false,key='',audience='',now=()=>Date.now(),onRevoke=()=>{}}={}){
 db.exec(`CREATE TABLE IF NOT EXISTS youth_profiles(user_id TEXT PRIMARY KEY,age_group TEXT NOT NULL,verified_until INTEGER NOT NULL DEFAULT 0,identity TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS youth_proofs(jti TEXT PRIMARY KEY,expires INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS youth_links(child_id TEXT PRIMARY KEY,guardian_id TEXT NOT NULL,active INTEGER NOT NULL,ai INTEGER NOT NULL,alerts INTEGER NOT NULL,version TEXT NOT NULL,agreed_at INTEGER NOT NULL,daily_minutes INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS youth_codes(hash TEXT PRIMARY KEY,child_id TEXT NOT NULL,expires INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS youth_usage(user_id TEXT NOT NULL,day TEXT NOT NULL,seconds INTEGER NOT NULL,last INTEGER NOT NULL,start INTEGER NOT NULL,reminded INTEGER NOT NULL,PRIMARY KEY(user_id,day));
 CREATE TABLE IF NOT EXISTS youth_alerts(id TEXT PRIMARY KEY,child_id TEXT NOT NULL,kind TEXT NOT NULL,created_at INTEGER NOT NULL);`);
 const configured=()=>enabled&&key.length>=32&&!!audience;
 const profile=id=>db.prepare('SELECT * FROM youth_profiles WHERE user_id=?').get(id);
 const link=id=>db.prepare('SELECT * FROM youth_links WHERE child_id=? AND active=1').get(id);
 const proof=(ticket,subject,purpose)=>{if(!configured())throw fail('真实年龄与监护关系核验待配置，未成年人暂不能使用',503);const p=verifyYouthProof(ticket,{key,subject,purpose,now:now(),audience});db.prepare('DELETE FROM youth_proofs WHERE expires<?').run(now());try{db.prepare('INSERT INTO youth_proofs VALUES(?,?)').run(p.jti,p.expiresAt);}catch{throw fail('核验凭据已经使用');}return p;};
 const preflight=(age,identity,ticket)=>{if(!configured())return;const p=verifyYouthProof(ticket,{key,subject:identity,purpose:'age',now:now(),audience});if(p.ageGroup!==age)throw fail('年龄段与核验结果不一致');if(age==='under14'&&(p.guardianPrivacyVerified!==true||p.guardianPolicyVersion!==YOUTH_VERSION))throw fail('不满14岁需先由已核验监护人同意必要个人信息处理');};
 const until=p=>Math.min(now()+30*86400000,Number.isSafeInteger(p.validUntil)?p.validUntil:now()+86400000);
 function enroll(id,age,identity,ticket){
  const old=profile(id);preflight(age,identity,ticket);
  if(configured()||minors.has(age)||minors.has(old?.age_group)){
   if(!old&&minors.has(age))db.prepare('INSERT INTO youth_profiles VALUES(?,?,0,?)').run(id,age,identity);
   const p=proof(ticket,identity,'age');if(!['adult','minor14','under14'].includes(p.ageGroup)||p.ageGroup!==age)throw fail('年龄段与核验结果不一致');
   db.prepare('INSERT OR REPLACE INTO youth_profiles VALUES(?,?,?,?)').run(id,age,until(p),identity);
   if(old?.age_group!==age){db.prepare('UPDATE youth_links SET active=0,ai=0 WHERE child_id=?').run(id);onRevoke(id);}
  }else if(!old)db.prepare('INSERT INTO youth_profiles VALUES(?,?,0,?)').run(id,'adult',identity);
  return status(id);
 }
 function state(id){const p=profile(id);return p?.age_group||'adult';}
 function status(id){const p=profile(id),l=link(id);return {version:YOUTH_VERSION,ageGroup:state(id),minor:minors.has(state(id)),ageVerified:!!p&&p.verified_until>now(),guardianLinked:!!l,guardianAIConsent:!!l?.ai,guardianAlerts:!!l?.alerts,dailyMinutes:l?.daily_minutes||(state(id)==='under14'?30:60),verificationConfigured:configured(),guardianRelationship:'需通过核验服务确认；绑定不授予读取聊天、日记或记忆的权限'};}
 function issueCode(id){const p=profile(id);if(!minors.has(p?.age_group)||p.verified_until<=now())throw fail('需先完成年龄核验');db.prepare('DELETE FROM youth_codes WHERE child_id=? OR expires<=?').run(id,now());const code=randomBytes(18).toString('base64url');db.prepare('INSERT INTO youth_codes VALUES(?,?,?)').run(hash(code),id,now()+10*60000);return {code,expiresAt:now()+10*60000};}
 function approve(guardian,{code,ticket,privacyConsent,aiConsent,alertsConsent,policyVersion,dailyMinutes}){
  if(privacyConsent!==true||policyVersion!==YOUTH_VERSION)throw fail('请明确同意当前监护说明');
  const c=db.prepare('SELECT * FROM youth_codes WHERE hash=? AND expires>?').get(hash(String(code||'')),now());if(!c||c.child_id===guardian)throw fail('绑定码无效或不能绑定本人');
  const child=profile(c.child_id);if(!child||child.verified_until<=now()||!minors.has(child.age_group))throw fail('孩子的年龄核验已失效');
  if(minors.has(state(guardian)))throw fail('未成年人不能批准监护授权');
  const existing=link(c.child_id);if(existing&&existing.guardian_id!==guardian)throw fail('已绑定其他监护人，需先处理原授权');
  const p=proof(ticket,guardian,'guardian');if(p.ageGroup!=='adult'||p.childId!==c.child_id||p.relationshipVerified!==true)throw fail('监护关系未通过核验');
  const max=child.age_group==='under14'?30:60;const minutes=dailyMinutes===undefined?max:Number(dailyMinutes);if(!Number.isInteger(minutes)||minutes<5||minutes>max)throw fail('每日时长超出允许范围',400);
  db.prepare('INSERT OR REPLACE INTO youth_profiles VALUES(?,?,?,?)').run(guardian,'adult',until(p),profile(guardian)?.identity||'');
  db.prepare('INSERT OR REPLACE INTO youth_links VALUES(?,?,1,?,?,?,?,?)').run(c.child_id,guardian,Number(aiConsent===true),Number(alertsConsent===true),YOUTH_VERSION,now(),minutes);
  db.prepare('DELETE FROM youth_codes WHERE child_id=?').run(c.child_id);onRevoke(c.child_id);return {ok:true,childId:c.child_id};
 }
 function revoke(actor,child){const l=link(child);if(!l||![l.guardian_id,child].includes(actor))throw fail('没有此授权的管理权限');db.prepare('UPDATE youth_links SET active=0,ai=0,alerts=0 WHERE child_id=?').run(child);onRevoke(child);return {ok:true};}
 function setLimits(actor,child,{dailyMinutes,alertsConsent}){const l=link(child);if(!l||l.guardian_id!==actor||profile(actor)?.verified_until<=now())throw fail('没有此账号的有效监护管理权限');const max=state(child)==='under14'?30:60;const minutes=Number(dailyMinutes);if(!Number.isInteger(minutes)||minutes<5||minutes>max)throw fail('每日时长超出允许范围',400);db.prepare('UPDATE youth_links SET daily_minutes=?,alerts=? WHERE child_id=?').run(minutes,Number(alertsConsent===true),child);return {ok:true,childId:child};}
 function suspect(id){if(!minors.has(state(id))){db.prepare('INSERT OR REPLACE INTO youth_profiles VALUES(?,?,0,?)').run(id,'minor14',profile(id)?.identity||'');onRevoke(id);}}
 function guard(id,{model=false}={}){
  const verified=profile(id);if(configured()&&(!verified||verified.verified_until<=now()))throw fail('请先完成可信年龄核验，不能仅凭自报年龄进入服务');
  if(!minors.has(state(id)))return;
  const p=profile(id),l=link(id);if(!configured()||!p||p.verified_until<=now())throw fail('需完成年龄核验或申请年龄信息更正');
  const guardian=l&&profile(l.guardian_id);if(!l||l.version!==YOUTH_VERSION||!guardian||guardian.verified_until<=now())throw fail('需由已核验监护人完成授权；撤回后需重新授权');
  if(model&&!l.ai)throw fail('监护人尚未单独同意模型处理，日记与目标仍可使用');
 }
 function tick(id,{chat=false}={}){
  if(!minors.has(state(id)))return {minor:false};guard(id,{model:chat});
  const time=now(),date=new Date(time);const day=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Shanghai'}).format(date);const hour=Number(new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Shanghai',hour:'2-digit',hourCycle:'h23'}).format(date));
  let u=db.prepare('SELECT * FROM youth_usage WHERE user_id=? AND day=?').get(id,day)||{seconds:0,last:time,start:time,reminded:time};
  const gap=Math.max(0,time-u.last);u.seconds+=Math.floor(Math.min(gap,90000)/1000);if(gap>90000){u.start=time;u.reminded=time;}
  const remind=time-u.reminded>=20*60000;if(remind)u.reminded=time;
  db.prepare('INSERT OR REPLACE INTO youth_usage VALUES(?,?,?,?,?,?)').run(id,day,u.seconds,time,u.start,u.reminded);
  const minutes=status(id).dailyMinutes;const blocked=hour>=22||hour<6||u.seconds>=minutes*60||time-u.start>=30*60000;
  if(chat&&blocked)throw fail('现在该休息了。未成年人模式已暂停聊天，日记和小目标仍可使用。',429);
  const local=new Date(time+8*3600000);const quietSeconds=(22-local.getUTCHours())*3600-local.getUTCMinutes()*60-local.getUTCSeconds();const secondsLeft=Math.max(0,Math.min(minutes*60-u.seconds,1800-Math.floor((time-u.start)/1000),quietSeconds));
  return {deadlineMs:time+secondsLeft*1000,minor:true,usedMinutes:Math.floor(u.seconds/60),dailyMinutes:minutes,remind,chatBlocked:blocked,quietHours:'22:00—次日06:00（北京时间）'};
 }
 function children(guardian){if(db.prepare('SELECT child_id FROM youth_links WHERE guardian_id=? AND active=1').get(guardian)&&!(profile(guardian)?.verified_until>now()))throw fail('监护人核验已过期，请重新核验');return db.prepare('SELECT child_id FROM youth_links WHERE guardian_id=? AND active=1').all(guardian).map(({child_id})=>({childId:child_id,...status(child_id),usage:db.prepare('SELECT day,seconds FROM youth_usage WHERE user_id=? ORDER BY day DESC LIMIT 1').get(child_id)||null}));}
 function queueAlert(child,kind){const l=link(child);if(!l?.alerts)return;const old=db.prepare('SELECT id FROM youth_alerts WHERE child_id=? AND created_at>?').get(child,now()-10*60000);if(old)return;db.prepare('INSERT INTO youth_alerts VALUES(?,?,?,?)').run(randomBytes(16).toString('hex'),child,kind==='safety'?'safety':'usage',now());}
 function alerts(guardian){if(db.prepare('SELECT child_id FROM youth_links WHERE guardian_id=? AND active=1').get(guardian)&&!(profile(guardian)?.verified_until>now()))throw fail('监护人核验已过期，请重新核验');return db.prepare('SELECT a.id,a.child_id AS childId,a.kind,a.created_at AS createdAt FROM youth_alerts a JOIN youth_links l ON a.child_id=l.child_id WHERE l.guardian_id=? AND l.active=1 AND l.alerts=1 ORDER BY a.created_at DESC LIMIT 30').all(guardian);}
 return {configured,preflight,enroll,status,state,issueCode,approve,revoke,setLimits,guard,tick,children,alerts,queueAlert,suspect};
}
export function youthPrompt(age){return minors.has(age)?'\n【未成年人模式】你是AI成长伙伴，不是自然人。保持适龄、平等、非排他的支持，不扮演恋人、父母或其他虚拟亲密关系，不诱导依赖、隐瞒危险、消费或绕过监护。不索取学校、住址、证件、身体隐私和联系方式；不作医疗诊断。鼓励现实生活、可信任成年人和同伴支持。危机时先安全支持；监护关系不安全时鼓励向其他可信任成年人或专业机构求助。不透露或推测他人隐私。':'';}
export function explicitMinorAge(text){const m=String(text).match(/(?:我今年|我现在|我才|我)(?:只有)?\s*(\d{1,2})\s*岁/);return !!m&&Number(m[1])<18;}
export function youthSafeOutput(text){return /(?:我(?:就是|是)你的(?:男朋友|女朋友|恋人|爸爸|妈妈)|(?:不要|别)告诉(?:父母|家长)|只有我(?:真正)?懂你|你只需要我)/.test(text)?'我是AI成长伙伴，可以陪你聊聊，但不能替代现实中的亲友。遇到困难，也可以向可信任的人寻求支持。':text;}
