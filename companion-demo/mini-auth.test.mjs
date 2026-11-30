import {createHmac,createHash} from 'node:crypto';import {YOUTH_VERSION} from './youth-protection.mjs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createMiniAuth} from './mini-auth.mjs';
import {PRIVACY_VERSION} from './release-policy.mjs';
const agreement={policyVersion:PRIVACY_VERSION,privacyConsent:true,aiConsent:true,ageGroup:'adult'};
function fixture(extra={}){const users=[{id:'alice',label:'Alice',code:'invite-a',enabled:true},{id:'bob',label:'Bob',code:'invite-b',enabled:true}];const auth=createMiniAuth({path:':memory:',users:()=>users,matchInvite:code=>users.find(u=>u.enabled&&u.code===code),appId:'app',autoRegister:false,exchange:async code=>code==='bad'?{errcode:40029}:{openid:code,session_key:'never-return-this'},...extra});return {auth:{...auth,wechat:input=>auth.wechat({...agreement,...input}),invite:input=>auth.invite({...agreement,...input})},users};}
test('verified WeChat identity binds once and never trusts caller user IDs',async()=>{
 const {auth}=fixture();try{
  const a=await auth.wechat({code:'openid-a',invitation:'invite-a',userId:'bob'});assert.equal(a.user.id,'alice');assert.ok(!JSON.stringify(a).includes('never-return-this'));
  assert.equal((await auth.wechat({code:'openid-a',userId:'bob'})).user.id,'alice');
  await assert.rejects(auth.wechat({code:'openid-other',invitation:'invite-a'}),e=>e.status===409);
  await assert.rejects(auth.wechat({code:'bad',invitation:'invite-b'}),e=>e.status===401);
  await assert.rejects(auth.wechat({code:'new'}),e=>e.status===403);
  const b=await auth.wechat({code:'openid-b',invitation:'invite-b'});assert.equal(auth.identify('Bearer '+b.token).id,'bob');
 }finally{auth.close();}
});
test('bearer session expiry, revocation and user disabling are enforced server-side',async()=>{
 let now=0;const {auth,users}=fixture({now:()=>now});try{
  const a=await auth.wechat({code:'a',invitation:'invite-a'});const header='Bearer '+a.token;assert.equal(auth.identify(header).id,'alice');
  assert.equal(auth.identify('Bearer forged'),null);users[0].enabled=false;assert.equal(auth.identify(header),null);users[0].enabled=true;
  auth.revoke(header);assert.equal(auth.identify(header),null);
  const b=await auth.wechat({code:'a'});now=b.expiresAt;assert.equal(auth.identify('Bearer '+b.token),null);
 }finally{auth.close();}
});
test('invite-only login requires explicit server enable; unconfigured WeChat fails clearly',async()=>{
 const {auth}=fixture({appId:undefined});try{await assert.rejects(auth.wechat({code:'x',invitation:'invite-a'}),e=>e.status===503);assert.throws(()=>auth.invite({invitation:'invite-a'}),e=>e.status===403);}finally{auth.close();}
 const {auth:enabled}=fixture({allowInvite:true});try{assert.equal(enabled.invite({invitation:'invite-b'}).user.id,'bob');}finally{enabled.close();}
});

test('verified WeChat login creates isolated persistent accounts without invitations',async()=>{
 const {auth}=fixture({autoRegister:true});try{
  const a=await auth.wechat({code:'new-a',userId:'bob',invitation:'invite-b'});
  const b=await auth.wechat({code:'new-b'});
  assert.notEqual(a.user.id,b.user.id);assert.notEqual(a.user.id,'bob');
  assert.equal((await auth.wechat({code:'new-a'})).user.id,a.user.id);
  assert.equal(auth.identify('Bearer '+a.token).id,a.user.id);
  assert.equal(auth.identify('Bearer '+b.token).id,b.user.id);
  await assert.rejects(auth.wechat({code:'bad'}),e=>e.status===401);
 }finally{auth.close();}
});

test('minor login and guardian withdrawal invalidate sessions without exposing identity evidence',async()=>{
 const key='synthetic-proof-test-'.repeat(4);let nonce=0;const sign=(subject,purpose,extra)=>{const p={subject,purpose,audience:'app',jti:'nonce-'+String(++nonce).padStart(20,'0'),expiresAt:Date.now()+60000,verified:true,...extra};const b=Buffer.from(JSON.stringify(p)).toString('base64url');return b+'.'+createHmac('sha256',key).update(b).digest('base64url');};
 const auth=createMiniAuth({path:':memory:',users:()=>[],matchInvite:()=>null,appId:'app',youthEnabled:true,youthKey:key,exchange:async code=>({openid:code})});
 const identity=id=>createHash('sha256').update('app:'+id).digest('hex');
 try{
  const child=await auth.wechat({...agreement,ageGroup:'under14',code:'child',verificationTicket:sign(identity('child'),'age',{ageGroup:'under14',guardianPrivacyVerified:true,guardianPolicyVersion:YOUTH_VERSION})});assert.equal(child.user.ageGroup,'under14');assert.equal(auth.modelAllowed(child.user.id),false);
  const guardian=await auth.wechat({...agreement,code:'guardian',verificationTicket:sign(identity('guardian'),'age',{ageGroup:'adult'})});
  auth.youth.approve(guardian.user.id,{code:auth.youth.issueCode(child.user.id).code,ticket:sign(guardian.user.id,'guardian',{ageGroup:'adult',childId:child.user.id,relationshipVerified:true}),privacyConsent:true,aiConsent:true,alertsConsent:false,policyVersion:YOUTH_VERSION});
  assert.equal(auth.identify('Bearer '+child.token),null);assert.equal(auth.modelAllowed(child.user.id),false);
  await auth.wechat({...agreement,ageGroup:'under14',code:'child',verificationTicket:sign(identity('child'),'age',{ageGroup:'under14',guardianPrivacyVerified:true,guardianPolicyVersion:YOUTH_VERSION})});assert.equal(auth.modelAllowed(child.user.id),true);auth.youth.revoke(guardian.user.id,child.user.id);assert.equal(auth.modelAllowed(child.user.id),false);
  await assert.rejects(auth.wechat({...agreement,code:'child'}));
 }finally{auth.close();}
});
