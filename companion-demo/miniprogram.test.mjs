import {test} from 'node:test';import assert from 'node:assert/strict';import {createRequire} from 'node:module';
const require=createRequire(import.meta.url);const {utf8Decoder,sseParser}=require('./miniprogram/utils/sse.js');
test('WeChat decoder preserves Chinese and emoji split at every network byte with CRLF SSE',()=>{
 const input='event: delta\r\ndata: {"text":"小棘🦔听见你了"}\r\n\r\nevent: done\ndata: {}\n\n';const bytes=new TextEncoder().encode(input);
 for(let split=0;split<=bytes.length;split++){const events=[];const decoder=utf8Decoder(),parser=sseParser((event,data)=>events.push({event,data}));parser.push(decoder.push(bytes.slice(0,split).buffer));parser.push(decoder.push(bytes.slice(split).buffer));parser.push(decoder.push(null,true),true);assert.equal(events[0].data.text,'小棘🦔听见你了');assert.equal(events[1].event,'done');}
});
test('invalid UTF8 is replaced; incomplete SSE is flushed and malformed JSON fails',()=>{
 const decoder=utf8Decoder();assert.equal(decoder.push(Uint8Array.from([0xf0,0x80,0x80,0x80]).buffer).includes('\ufffd'),true);
 const results=[];const parser=sseParser((event,data)=>results.push(data));parser.push('event: done\ndata: {"ok":true}',true);assert.equal(results[0].ok,true);
 assert.throws(()=>sseParser(()=>{}).push('data: {broken}\n\n'));
});
test('mini client consumes chunked responses, attaches identity, and never automatically retries failed replies',async()=>{
 const config=require('./miniprogram/config.js');config.apiBase='https://mini.internal.test';const store=new Map();let sends=0,chunkHandler;
 globalThis.wx={getStorageSync:k=>store.get(k),setStorageSync:(k,v)=>store.set(k,v),removeStorageSync:k=>store.delete(k),request(options){sends++;assert.equal(options.header.Authorization,'Bearer token');assert.equal(options.header['X-Trial-User'],'alice');queueMicrotask(()=>{chunkHandler({data:new TextEncoder().encode('event: delta\ndata: {"text":"你好"}\n\nevent: done\ndata: {}\n\n').buffer});options.success({statusCode:200});});return {onChunkReceived(fn){chunkHandler=fn;},abort(){}};}};
 store.set('xiaoj:session:'+config.apiBase,{token:'token',user:{id:'alice'},expiresAt:Date.now()+10000});const api=require('./miniprogram/utils/api.js');
 const events=[];await api.streamChat('你好',(e,d)=>events.push([e,d])).promise;assert.equal(events[0][1].text,'你好');assert.equal(sends,1);
 wx.request=options=>{sends++;queueMicrotask(()=>options.fail({errMsg:'network failure'}));return {abort(){}};};await assert.rejects(api.streamChat('test',()=>{}).promise,/network failure/);assert.equal(sends,2);
 config.apiBase='http://localhost.attacker.invalid:3030';config.environment='development';config.allowLocalHttp=true;
 await assert.rejects(api.request('/mini/me'),/HTTPS/);assert.equal(sends,2);
 config.apiBase='http://127.0.0.1:3030';store.set('xiaoj:session:'+config.apiBase,{token:'token',user:{id:'alice'},expiresAt:Date.now()+10000});
 wx.request=options=>{sends++;assert.ok(options.url.startsWith('http://127.0.0.1:3030/'));queueMicrotask(()=>options.success({statusCode:200,data:{id:'alice'}}));return {abort(){}};};
 assert.equal((await api.request('/mini/me')).id,'alice');config.environment='production';await assert.rejects(api.request('/mini/me'),/HTTPS/);
 delete globalThis.wx;
});

 test('every registered mini page includes valid JSON and rendering entry files',async()=>{
 const {readFileSync,existsSync}=await import('node:fs');
 const app=JSON.parse(readFileSync(new URL('./miniprogram/app.json',import.meta.url),'utf8'));
 for(const page of app.pages){
  for(const ext of ['js','wxml','json'])assert.ok(existsSync(new URL('./miniprogram/'+page+'.'+ext,import.meta.url)),page+' missing '+ext);
  const config=JSON.parse(readFileSync(new URL('./miniprogram/'+page+'.json',import.meta.url),'utf8'));
  assert.equal(typeof config,'object');
 }
});

test('WXML conditional directives bind expressions rather than truthy literal strings',async()=>{
 const {readFileSync}=await import('node:fs');const app=JSON.parse(readFileSync(new URL('./miniprogram/app.json',import.meta.url),'utf8'));
 for(const page of app.pages){const wxml=readFileSync(new URL('./miniprogram/'+page+'.wxml',import.meta.url),'utf8');for(const match of wxml.matchAll(/wx:(?:if|elif)="([^"]*)"/g)){assert.match(match[1],/^\{\{.+\}\}$/,page+': '+match[0]);assert.ok(!match[1].includes('&amp;'),page+': expression must use native WXML operators');}}
});

test('native tab icons are bundled PNG files for both selection states',async()=>{
 const {readFileSync}=await import('node:fs');const app=JSON.parse(readFileSync(new URL('./miniprogram/app.json',import.meta.url),'utf8'));
 for(const tab of app.tabBar.list)for(const key of ['iconPath','selectedIconPath']){const bytes=readFileSync(new URL('./miniprogram/'+tab[key],import.meta.url));assert.equal(bytes.subarray(1,4).toString(),'PNG');assert.ok(bytes.length<40000);}
});

test('mini chat displays exact quota error from chunked HTTP JSON failures',async()=>{
 const config=require('./miniprogram/config.js');config.apiBase='https://quota.internal.test';const session={token:'token',user:{id:'alice'},expiresAt:Date.now()+10000};let handler;
 globalThis.wx={getStorageSync:()=>session,request(options){queueMicrotask(()=>{handler({data:new TextEncoder().encode(JSON.stringify({error:'今天的聊天额度用完了，日记和小目标仍可使用。'})).buffer});options.success({statusCode:429});});return {onChunkReceived(fn){handler=fn;},abort(){}};}};
 try{await assert.rejects(require('./miniprogram/utils/api.js').streamChat('hi',()=>{}).promise,/今天的聊天额度用完了，日记和小目标仍可使用。/);}finally{delete globalThis.wx;}
});

test('mini streaming burst patches one reply without retransmitting the history',async()=>{
 const {runInNewContext}=await import('node:vm');const {readFileSync}=await import('node:fs');let page;const patches=[];
 const api={streamChat(text,emit){return {promise:Promise.resolve().then(()=>{for(let i=0;i<1000;i++)emit('delta',{text:'字'});emit('done',{memorySources:[]});}),abort(){}};}};
 runInNewContext(readFileSync(new URL('./miniprogram/pages/chat/index.js',import.meta.url),'utf8'),{require:()=>api,Page:value=>page=value,setTimeout,clearTimeout,Date,wx:{}});
 page.data={...page.data,input:'你好',messages:Array.from({length:200},(_,i)=>({id:String(i),text:'old'}))};
 page.setData=function(patch){patches.push(patch);for(const [key,value]of Object.entries(patch)){const m=key.match(/^messages\[(\d+)\].text$/);if(m)this.data.messages[Number(m[1])].text=value;else this.data[key]=value;}};
 await page.send();assert.equal(page.data.messages.length,60);assert.equal(page.data.messages[59].text.length,1000);
 assert.equal(patches.filter(p=>'messages'in p).length,1);assert.equal(patches.filter(p=>Object.keys(p).some(k=>k.endsWith('].text'))).length,1);assert.ok(patches.length<=5);
});

test('journal without a session shows login state and does not issue unauthenticated data requests',async()=>{
 const {runInNewContext}=await import('node:vm');const {readFileSync}=await import('node:fs');let page,calls=0;
 runInNewContext(readFileSync(new URL('./miniprogram/pages/journal/index.js',import.meta.url),'utf8'),{require:()=>({session:()=>null,request:()=>{calls++;}}),Page:value=>page=value,wx:{switchTab(){}}});
 page.setData=function(p){Object.assign(this.data,p);};page.onShow();await page.load();assert.equal(page.data.logged,false);assert.equal(page.data.loading,false);assert.equal(calls,0);
});

test('expired mini sessions clear locally and stale 401 cannot erase a renewed login',async()=>{
 const config=require('./miniprogram/config.js');config.apiBase='https://race.internal.test';const api=require('./miniprogram/utils/api.js');let stored={token:'old',user:{id:'alice'},expiresAt:Date.now()-1},pending;
 globalThis.wx={getStorageSync:()=>stored,removeStorageSync:()=>stored=null,request(options){pending=options;return {};}};
 try{assert.equal(api.session(),null);stored={token:'old',user:{id:'alice'},expiresAt:Date.now()+10000};const request=api.request('/mini/me');stored={...stored,token:'new'};pending.success({statusCode:401,data:{error:'expired'}});await assert.rejects(request,/账号已切换/);assert.equal(stored.token,'new');}finally{delete globalThis.wx;}
});
test('leaving chat ignores late cancellation finalizers and preserves the next page data',async()=>{
 const {runInNewContext}=await import('node:vm');const {readFileSync}=await import('node:fs');let page,reject;
 const api={streamChat(text,emit){emit('delta',{text:'late'});return {promise:new Promise((a,b)=>reject=b),abort(){reject(new Error('aborted'));}};}};
 runInNewContext(readFileSync(new URL('./miniprogram/pages/chat/index.js',import.meta.url),'utf8'),{require:()=>api,Page:value=>page=value,setTimeout,clearTimeout,Date,wx:{}});
 page.pageEpoch=1;page.data={...page.data,input:'hello'};page.setData=function(p){Object.assign(this.data,p);};const sending=page.send();page.onHide();page.data.messages=[{id:'new',text:'new account content'}];page.data.error='';await sending;assert.equal(page.data.messages[0].text,'new account content');assert.equal(page.data.error,'');
});
test('journal drafts are cleared when the active account changes',async()=>{
 const {runInNewContext}=await import('node:vm');const {readFileSync}=await import('node:fs');let page,owner='alice';
 runInNewContext(readFileSync(new URL('./miniprogram/pages/journal/index.js',import.meta.url),'utf8'),{require:()=>({session:()=>({user:{id:owner}})}),Page:value=>page=value,wx:{}});page.setData=function(p){Object.assign(this.data,p);};page.load=()=>{};page.onShow();page.data.note='Alice private draft';page.data.share=true;owner='bob';page.onShow();assert.equal(page.data.note,'');assert.equal(page.data.share,false);
});
