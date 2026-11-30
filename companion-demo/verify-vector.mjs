import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { randomUUID } from 'node:crypto';
import { createMemoryAgent } from './memory-agent.mjs';
import { createVectorStore } from './vector-store.mjs';
const root = new URL('./data/vector-verification-'+randomUUID()+'/',import.meta.url);
mkdirSync(root,{recursive:true});
const {fileURLToPath} = await import('node:url');
const memory=createMemoryAgent(fileURLToPath(new URL('memory.sqlite',root)));
let vector=createVectorStore(fileURLToPath(root));
async function ready(){vector.start();for(let i=0;i<120;i++){if(vector.status().ready)return;if(vector.status().error)throw Error(vector.status().error);await new Promise(r=>setTimeout(r,250));}throw Error('vector startup timeout');}
try{
 const examples=[['presentation','上周我给整个部门做项目汇报时很紧张。'],['food','我喜欢吃热腾腾的面条。'],['running','周末我会去公园跑步。']];
 for(const[id,content]of examples){memory.archive({id,conversation:'synthetic-fixture',role:'user',content});memory.accept(id,[]);}
 const query='明天的演讲让我忐忑'; assert.equal(memory.search(query).length,0);
 await ready();await vector.sync(memory.vectorDocuments());
 const hits=(await vector.search(query)).matches;
 assert.equal(hits[0]?.id,'presentation');
 assert.ok(memory.recall(query,null,hits).sources.some(s=>s.id==='presentation'));
 console.log('PASS real Chinese semantic recall without lexical matches:',JSON.stringify(hits));
 memory.feedback('presentation','forget');
 assert.ok(!memory.recall(query,null,hits).sources.some(s=>s.id==='presentation'));
 await vector.sync(memory.vectorDocuments());
 assert.ok(!(await vector.search(query)).matches.some(s=>s.id==='presentation'));
 console.log('PASS stale-hit filtering and physical vector deletion');
 // Release the local Qdrant lock before opening its persistent index again.
 vector.close();await new Promise(r=>setTimeout(r,1500));
 vector=createVectorStore(fileURLToPath(root));await ready();
 assert.equal(vector.status().indexed,2);
 console.log('PASS persistent vector index after restart');
}finally{memory.removeConversation('synthetic-fixture');await vector.sync([]).catch(()=>{});vector.close();memory.close();}
