import {createYouthProtection} from './youth-protection.mjs';
import {DatabaseSync} from 'node:sqlite';
import {createHash, randomBytes, randomUUID} from 'node:crypto';
import {chmodSync} from 'node:fs';
import {validateAgreement,PRIVACY_VERSION} from './release-policy.mjs';
const digest=value=>createHash('sha256').update(value).digest('hex');
export function createMiniAuth({path,users,matchInvite,appId=process.env.WECHAT_APP_ID,secret=process.env.WECHAT_APP_SECRET,allowInvite=process.env.MINI_ALLOW_INVITE_LOGIN==='true',autoRegister=true,youthEnabled=process.env.YOUTH_ENABLED==='true',youthKey=process.env.YOUTH_ATTESTATION_KEY||'',exchange,now=()=>Date.now()}){
  const db=new DatabaseSync(path);db.exec(`PRAGMA busy_timeout=5000; PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS mini_accounts(id TEXT PRIMARY KEY,label TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE IF NOT EXISTS mini_bindings(identity TEXT PRIMARY KEY,user_id TEXT NOT NULL UNIQUE);
    CREATE TABLE IF NOT EXISTS mini_sessions(hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,expires INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS mini_consent(user_id TEXT PRIMARY KEY,version TEXT NOT NULL,ai INTEGER NOT NULL,agreed_at INTEGER NOT NULL);`);
  if(path!==':memory:'&&process.platform!=='win32')chmodSync(path,0o600);
  const invalidateYouth=id=>{db.prepare('DELETE FROM mini_sessions WHERE user_id=?').run(id);db.prepare('UPDATE mini_consent SET ai=0 WHERE user_id=?').run(id);};
  const youth=createYouthProtection(db,{enabled:youthEnabled,key:youthKey,audience:appId,now,onRevoke:invalidateYouth});
  const findUser=id=>users().find(u=>u.id===id)||db.prepare('SELECT id,label,enabled FROM mini_accounts WHERE id=?').get(id);
  const publicUser=u=>({id:u.id,label:u.label});
  function issue(user,agreement){db.prepare('INSERT INTO mini_consent VALUES(?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET version=excluded.version,ai=excluded.ai,agreed_at=excluded.agreed_at').run(user.id,agreement.version,Number(agreement.ai),now());db.prepare('DELETE FROM mini_sessions WHERE expires<=?').run(now());const token=randomBytes(32).toString('hex');const expiresAt=now()+7*86400000;db.prepare('INSERT INTO mini_sessions VALUES(?,?,?)').run(digest(token),user.id,expiresAt);return {token,expiresAt,user:{...publicUser(user),ageGroup:youth.state(user.id)},aiConsent:agreement.ai,youth:youth.status(user.id)};}
  async function wechat(input){
    const agreement=validateAgreement(input,{allowYouth:youth.configured()});
    if(!appId||(!secret&&!exchange))throw Object.assign(new Error('微信登录尚未配置，请在服务端设置 AppID 和 AppSecret'),{status:503});
    if(typeof input.code!=='string'||!input.code||input.code.length>512)throw Object.assign(new Error('缺少有效微信登录 code'),{status:400});
    let result;
    try{result=exchange?await exchange(input.code):await(await fetch('https://api.weixin.qq.com/sns/jscode2session?'+new URLSearchParams({appid:appId,secret,js_code:input.code,grant_type:'authorization_code'}),{signal:AbortSignal.timeout(10000)})).json();}catch{throw Object.assign(new Error('微信登录服务暂不可用，请重新登录'),{status:502});}
    if(!result?.openid||result.errcode)throw Object.assign(new Error('微信登录凭证无效，请重新登录'),{status:401});
    const identity=digest(appId+':'+result.openid);youth.preflight(agreement.ageGroup,identity,input.verificationTicket);const binding=db.prepare('SELECT user_id FROM mini_bindings WHERE identity=?').get(identity);
    let user=binding?findUser(binding.user_id):null;
    if(binding&&(!user||!user.enabled))throw Object.assign(new Error('此测试账号已停用'),{status:403});
    if(!binding){
      if(autoRegister){
        db.exec('BEGIN IMMEDIATE');
        try{
          const existing=db.prepare('SELECT user_id FROM mini_bindings WHERE identity=?').get(identity);
          if(existing)user=findUser(existing.user_id);
          else{user={id:randomUUID(),label:'森林伙伴',enabled:true};db.prepare('INSERT INTO mini_accounts VALUES(?,?,1)').run(user.id,user.label);db.prepare('INSERT INTO mini_bindings VALUES(?,?)').run(identity,user.id);}
          db.exec('COMMIT');
        }catch(error){db.exec('ROLLBACK');throw error;}
        if(!user||!user.enabled)throw Object.assign(new Error('此账号已停用'),{status:403});
      }else{
        user=matchInvite(String(input.invitation||''));if(!user)throw Object.assign(new Error('首次登录需要独立邀请码'),{status:403});
        try{db.prepare('INSERT INTO mini_bindings VALUES(?,?)').run(identity,user.id);}catch{throw Object.assign(new Error('此邀请码已绑定其他微信账号'),{status:409});}
      }
    }
    youth.enroll(user.id,agreement.ageGroup,identity,input.verificationTicket);
    return issue(user,agreement);
  }
  function invite(input){if(youth.configured())throw Object.assign(new Error('已启用年龄核验，请使用微信及核验流程登录'),{status:403});if(!allowInvite)throw Object.assign(new Error('体验码独立登录未开放，请使用微信登录'),{status:403});const agreement=validateAgreement(input);const user=matchInvite(String(input.invitation||''));if(!user)throw Object.assign(new Error('邀请码无效'),{status:401});return issue(user,agreement);}
  function identify(header){const token=String(header||'').match(/^Bearer ([a-f0-9]{64})$/)?.[1];if(!token)return null;const session=db.prepare('SELECT s.user_id FROM mini_sessions s JOIN mini_consent c ON c.user_id=s.user_id WHERE s.hash=? AND s.expires>? AND c.version=?').get(digest(token),now(),PRIVACY_VERSION);const user=session?findUser(session.user_id):null;return user&&user.enabled?user:null;}
  function revoke(header){const token=String(header||'').match(/^Bearer ([a-f0-9]{64})$/)?.[1];if(token)db.prepare('DELETE FROM mini_sessions WHERE hash=?').run(digest(token));}
  function modelAllowed(id){try{youth.guard(id,{model:true});}catch{return false;}return db.prepare('SELECT ai FROM mini_consent WHERE user_id=? AND version=?').get(id,PRIVACY_VERSION)?.ai===1;}
  function withdraw(id){db.prepare('UPDATE mini_consent SET ai=0 WHERE user_id=?').run(id);db.prepare('DELETE FROM mini_sessions WHERE user_id=?').run(id);}
  function recordAgreement(id,agreement){db.prepare('INSERT INTO mini_consent VALUES(?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET version=excluded.version,ai=excluded.ai,agreed_at=excluded.agreed_at').run(id,agreement.version,Number(agreement.ai),now());}
  return {youth,wechat,invite,identify,revoke,modelAllowed,withdraw,recordAgreement,close:()=>db.close()};
}
