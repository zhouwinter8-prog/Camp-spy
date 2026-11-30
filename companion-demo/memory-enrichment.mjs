// Mem0-inspired multi-signal ranking, independently implemented over existing sources.
export const memoryEnhancement={version:'local-memory-plus-v1',reference:'https://github.com/mem0ai/mem0',mem0Installed:false,features:['explicit-entity-match','time-intent','confirmed-preference-timeline']};

export function explicitEntities(text){
 const result=[];
 // Require explicit roles/names; never resolve pronouns or merge people with the same name.
 const patterns=[
  ['person',/(?:朋友|同事|同学|室友|老师)(?:叫|名叫)?([\p{Script=Han}]{2,4}?)(?=[，。！？、\s]|今天|昨天|最近|明天|说|喜欢|负责|一起|正在|在)/gu],
  ['project',/(?:项目|活动|计划)(?:叫|名叫|名称是)?[“「《]([^”」》\n]{2,20})[”」》]/gu],
  ['person',/(?:我的名字是|我叫)([\p{Script=Han}]{2,4})(?=[，。！？、\s]|$)/gu]
 ];
 for(const [kind,pattern] of patterns)for(const match of String(text).matchAll(pattern))if(!result.some(e=>e.kind===kind&&e.name===match[1]))result.push({kind,name:match[1]});
 return result.slice(0,6);
}
export function temporalIntent(query){
 const text=String(query);
 if(/以前|之前|曾经|当时|那时候|过去/.test(text))return 'historical';
 if(/现在|目前|最近|最新|还喜欢|仍然/.test(text))return 'current';
 return 'unspecified';
}
export function preferenceSignals(row){
 const result=[];
 for(const atom of row.atoms||[]){
  if(atom.state!=='confirmed'||!['preference','correction'].includes(atom.kind))continue;
  const text=atom.evidence;
  if(/[？?]|如果|假如|可能|也许/.test(text))continue;
  const pattern=/(?:^|[，。；;])\s*(我(?:现在|目前|最近|以前|曾经)?)(不再喜欢|不喜欢|更喜欢|喜欢)([^，。！？；;]{1,30})/g;
  for(const match of text.matchAll(pattern)){
   // No inferred equivalence: only the exact same named preference is linked.
   const object=match[3].trim().replace(/^听/, '');
   result.push({object,positive:!match[2].startsWith('不'),historical:/以前|曾经/.test(match[1]),evidence:match[0].replace(/^[，。；;]/,'').trim()});
  }
 }
 return result;
}
export function enrichMemoryRows(query,rows){
 const intent=temporalIntent(query),entities=[];
 for(const row of rows)for(const entity of explicitEntities(row.content))if(String(query).includes(entity.name)&&!entities.some(e=>e.kind===entity.kind&&e.name===entity.name))entities.push(entity);
 const signals=new Map(rows.map(row=>[row.id,preferenceSignals(row)]));
 const newest=new Map();
 for(const row of rows){
  if(!row.time_known||!Number.isFinite(Date.parse(row.created_at)))continue;
  for(const fact of signals.get(row.id))if(!fact.historical){
   const prior=newest.get(fact.object),time=Date.parse(row.created_at);
   if(!prior||time>prior.time)newest.set(fact.object,{id:row.id,time,positive:fact.positive});
  }
 }
 return rows.map(row=>{
  const matchedEntities=entities.filter(e=>row.content.includes(e.name));
  const facts=signals.get(row.id);
  const changes=facts.flatMap(fact=>{
   const latest=newest.get(fact.object);
   if(!latest||latest.id===row.id||latest.positive===fact.positive)return [];
   // Unknown dates are uncertain, never evidence that a record is older.
   const older=fact.historical||(row.time_known&&Date.parse(row.created_at)<latest.time);
   return older?[{object:fact.object,newerSource:latest.id}]:[];
  });
  let temporalBoost=0;
  if(intent==='historical'&&(changes.length||facts.some(f=>f.historical)||/以前|曾经|当时/.test(row.content)))temporalBoost=.18;
  else if(intent==='current')temporalBoost=changes.length?-.18:facts.some(f=>!f.historical)?.06:0;
  else if(changes.length)temporalBoost=-.1;
  const score=row.score+Math.min(.1,matchedEntities.length*.05)+temporalBoost;
  return {...row,score,entities:matchedEntities,temporalIntent:intent,preferenceChanges:changes,retrieval:row.retrieval+(matchedEntities.length?' + 实体':'')+(temporalBoost?' + 时间':'')};
 }).sort((a,b)=>b.score-a.score);
}
