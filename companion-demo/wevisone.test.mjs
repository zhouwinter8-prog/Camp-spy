import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {createWevisoneStore} from './wevisone.mjs';

test('visual evidence is separate, persists across sessions, preserves uncertainty and revokes old replies',()=>{
 const db=new DatabaseSync(':memory:');const store=createWevisoneStore(db);
 try{
  const observation={id:1,name:'蓝鲸书店',category:'店铺',status:'candidate',day:'2026-11-30',source_ts:2};
  store.sync({session:'a',observations:[observation]});
  store.sync({session:'b',observations:[]});
  const old=store.context({session:'b',execution:{reply:'待确认',status:'待确认'}},'蓝鲸书店');
  assert.equal(old.sources[0].source,'sensor');assert.equal(old.sources[0].status,'candidate');
  assert.deepEqual(store.context({session:'b'},'书店',{recall:false}).sources,[]);
  assert.match(old.prompt,/标识不是入口/);assert.equal(db.prepare("SELECT count(*) n FROM sqlite_master WHERE name='utterances'").get().n,0);
  store.recordReply(3,old.sources);assert.equal(store.allowsReply(3),true);
  store.sync({session:'a',observations:[{...observation,status:'disputed'}]});
  assert.equal(store.allowsReply(3),false);
  store.sync({session:'a',observations:[]});assert.equal(store.context({session:'b'},'书店').sources.length,0);
 }finally{db.close();}
});
test('invalid snapshots roll back without losing existing evidence',()=>{
 const db=new DatabaseSync(':memory:');const store=createWevisoneStore(db);
 try{store.sync({session:'a',observations:[{id:1,status:'verified',name:'药店'}]});
 assert.throws(()=>store.sync({session:'a',observations:[{id:2,status:'invented'}]}));
 assert.equal(store.context({session:'a'},'药店').sources.length,1);
 assert.throws(()=>store.context({session:'../../data'},'hello'));
 }finally{db.close();}
});
