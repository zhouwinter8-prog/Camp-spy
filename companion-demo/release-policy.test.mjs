import {test} from 'node:test';import assert from 'node:assert/strict';import {createRequire} from 'node:module';
import {createMiniAuth} from './mini-auth.mjs';import {PRIVACY_VERSION,validateAgreement,createLimiter,legalNotice} from './release-policy.mjs';
const agreement={policyVersion:PRIVACY_VERSION,privacyConsent:true,aiConsent:true,ageGroup:'adult'};
test('no silent consent, no stale policy, and no fake guardian bypass for minors',()=>{
 for(const input of [null,[],{}, {...agreement,privacyConsent:false},{...agreement,policyVersion:'old'},{...agreement,ageGroup:'under14',guardianConsent:true},{...agreement,ageGroup:'minor14',guardianVerified:true}])assert.throws(()=>validateAgreement(input));
 assert.equal(validateAgreement({...agreement,aiConsent:false}).ai,false);assert.equal(legalNotice({}).publicReleaseReady,false);
});
test('separate model consent can be refused and withdrawn; all sessions are revoked',()=>{
 const users=[{id:'a',label:'A',enabled:true}];const auth=createMiniAuth({path:':memory:',users:()=>users,matchInvite:()=>users[0],allowInvite:true});try{
  const a=auth.invite({...agreement,aiConsent:false});assert.ok(auth.identify('Bearer '+a.token));assert.equal(auth.modelAllowed('a'),false);
  const b=auth.invite(agreement);assert.equal(auth.modelAllowed('a'),true);auth.withdraw('a');assert.equal(auth.modelAllowed('a'),false);assert.equal(auth.identify('Bearer '+a.token),null);assert.equal(auth.identify('Bearer '+b.token),null);
 }finally{auth.close();}
});
test('bounded rate limiter resets with time and keeps accounts independent',()=>{let now=0;const l=createLimiter({limit:2,windowMs:100,now:()=>now});assert.ok(l.take('a'));assert.ok(l.take('a'));assert.equal(l.take('a'),false);assert.ok(l.take('b'));now=101;assert.ok(l.take('a'));});
test('usage reminder fires after two active hours and resets after a real idle gap',()=>{
 const require=createRequire(import.meta.url);const {usageStep}=require('./miniprogram/utils/usage.js');let state=usageStep(null,0).state;
 for(let i=1;i<120;i++){const r=usageStep(state,i*60000);assert.equal(r.remind,false);state=r.state;}
 assert.equal(usageStep(state,120*60000).remind,true);assert.equal(usageStep(state,126*60000).remind,false);
});
