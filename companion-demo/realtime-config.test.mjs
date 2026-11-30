import test from 'node:test';import assert from 'node:assert/strict';import{DatabaseSync}from'node:sqlite';
import{createRealtimeConfig,validateRealtime}from'./realtime-config.mjs';
test('real-time settings reject unsupported feature activation and unsafe time windows',()=>{
 assert.throws(()=>validateRealtime({transport:'webrtc'}));assert.throws(()=>validateRealtime({confidence:.1}));assert.throws(()=>validateRealtime({startMs:1}));assert.throws(()=>validateRealtime({stopMs:300.5}));assert.throws(()=>validateRealtime({turnDetection:'unknown'}));assert.throws(()=>validateRealtime({interruptionProfile:'unsafe'}));assert.equal(validateRealtime({interruptionProfile:'headphones'}).interruptionProfile,'headphones');
 assert.equal(validateRealtime({turnDetection:'silence',startMs:80}).startMs,80);
});
test('supported voice configuration persists while credentials are only reported as booleans',()=>{
 const db=new DatabaseSync(':memory:');try{
  const settings=createRealtimeConfig(db,{env:{CARTESIA_API_KEY:'private-test-value'}});
  settings.save({turnDetection:'silence',stopMs:900});const next=createRealtimeConfig(db,{env:{}});assert.equal(next.get().stopMs,900);
  const catalog=settings.catalog();assert.ok(!JSON.stringify(catalog).includes('private-test-value'));
  const capability=catalog.capabilities.find(c=>c.id==='cloudTTS');assert.equal(capability.credentials.CARTESIA_API_KEY,true);assert.notEqual(capability.state,'已接入');
 }finally{db.close()}
});
