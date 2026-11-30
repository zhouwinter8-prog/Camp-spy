import {createHash} from 'node:crypto';
export const relationshipMemoryInfo={version:'relationship-memory-v1',reference:'https://microsoft.github.io/graphrag/',method:'explicit facts + bounded local graph retrieval',graphragInstalled:false};
const roles='男朋友|女朋友|同事|朋友|室友|同学|老师|姐姐|哥哥|妹妹|弟弟|妈妈|爸爸|伴侣';
const person=(name,scope='')=>({type:'person',name,scope});
const project=name=>({type:'project',name:name.replace(/^[“「《]|[”」》]$/g,'').trim()});
const self={type:'self',name:'你',scope:''};
const hash=value=>createHash('sha256').update(value).digest('hex').slice(0,20);
export function extractRelationships(evidence){
 const text=String(evidence).trim();
 if(/[？?]|假如|如果|也许|可能|听说|据说|小说|故事|扮演/.test(text))return [];
 const result=[];
 for(const sentence of text.split(/[。；;\n]/).map(s=>s.trim()).filter(Boolean)){
  let match;
  // Parse whole explicit clauses only; no guessed relationships from co-occurrence.
  if((match=sentence.match(new RegExp(`^([\\p{Script=Han}]{2,4}?)(以前|曾经|现在|目前)?(不再是|不是|是)我(?:的)?(前)?(${roles})$`,'u')))){
   const [,name,time,verb,former,role]=match;
   result.push({subject:person(name,role),predicate:'与你的关系',object:{type:'role',name:role,scope:''},historical:!!former||/以前|曾经/.test(time||''),negated:verb!=='是'});
  }else if((match=sentence.match(new RegExp(`^我(?:的)?(${roles})(?:叫|是)([\\p{Script=Han}]{2,4})$`,'u')))){
   result.push({subject:person(match[2],match[1]),predicate:'与你的关系',object:{type:'role',name:match[1],scope:''},historical:false,negated:false});
  }else if((match=sentence.match(/^([\p{Script=Han}]{2,4})和我一起(?:做|负责|参与)([“「《]?[^，。！？]{2,20}项目[”」》]?)$/u))){
   result.push({subject:person(match[1]),predicate:'参与',object:project(match[2]),historical:false,negated:false},{subject:self,predicate:'参与',object:project(match[2]),historical:false,negated:false});
  }else if((match=sentence.match(/^([\p{Script=Han}]{2,4})是([“「《]?[^，。！？]{2,20}项目[”」》]?)(?:的)?负责人$/u))){
   result.push({subject:person(match[1]),predicate:'负责',object:project(match[2]),historical:false,negated:false});
  }else if((match=sentence.match(/^([“「《]?[^，。！？]{2,20}项目[”」》]?)(?:的)?负责人是([\p{Script=Han}]{2,4})$/u))){
   result.push({subject:person(match[2]),predicate:'负责',object:project(match[1]),historical:false,negated:false});
  }
 }
 return result;
}

export function buildRelationshipGraph(facts){
 const raw=facts.flatMap(fact=>extractRelationships(fact.evidence).map(edge=>({...edge,source:fact.source,evidence:fact.evidence,recordedAt:fact.recordedAt})));
 const scopes=new Map();
 for(const edge of raw)for(const node of [edge.subject,edge.object])if(node.type==='person'&&node.scope){const set=scopes.get(node.name)||new Set();set.add(node.scope);scopes.set(node.name,set);}
 const nodes=new Map(),edges=[];
 function resolve(node){
  const known=scopes.get(node.name);
  const scope=node.scope||(node.type==='person'&&known?.size===1?[...known][0]:'');
  const value={...node,scope,id:hash(JSON.stringify([node.type,node.name,scope])),ambiguous:node.type==='person'&&known?.size>1};nodes.set(value.id,value);return value;
 }
 for(const rawEdge of raw){
  const subject=resolve(rawEdge.subject),object=resolve(rawEdge.object);
  edges.push({...rawEdge,subject:subject.id,object:object.id,id:hash(JSON.stringify([rawEdge.source,subject.id,rawEdge.predicate,object.id,rawEdge.negated,rawEdge.historical]))});
 }
 // Preserve history; report changes rather than silently overwriting relationships.
 for(const edge of edges){
  edge.newerSources=edges.filter(other=>other.subject===edge.subject&&other.object===edge.object&&other.predicate===edge.predicate&&(other.negated!==edge.negated||other.historical!==edge.historical)&&other.recordedAt&&edge.recordedAt&&Date.parse(other.recordedAt)>Date.parse(edge.recordedAt)).map(other=>other.source);
 }
 return {nodes:[...nodes.values()],edges};
}

export function relationshipLookup(graph,query,{history=[]}={}){
 const text=String(query),nodeMap=new Map(graph.nodes.map(n=>[n.id,n]));
 let targets=graph.nodes.filter(n=>['person','project'].includes(n.type)&&text.includes(n.name));
 let pronoun=false;
 if(!targets.length&&/(?:^|[，。！？\s]|我觉得|因为|但是|可是|不过|而且|说)[他她](?:们)?(?=今天|昨天|又|没|不|在|说|是|会|能|让|给|帮|最近|怎么|到底|已经|还|也|的|[，。！？\s]|$)/.test(text)){
  // Only the latest user turn supplies candidates. Never read the assistant's guesses as facts.
  const previous=[...history.slice(-6)].reverse().find(row=>row.role==='user')?.content||'';
  targets=graph.nodes.filter(n=>n.type==='person'&&previous.includes(n.name));pronoun=true;
 }
 const targetIds=new Set(targets.map(n=>n.id)),selected=new Map();let connected=new Set(targetIds);
 // Two graph hops, max twelve edges. No community inference or transitive relationship assertions.
 for(let hop=0;hop<2;hop++){
  const next=new Set();
  for(const edge of graph.edges){
   if(selected.size>=12)break;
   if(!connected.has(edge.subject)&&!connected.has(edge.object))continue;
   // Role labels and the user node must not link every friend or every project together.
   const ends=[edge.subject,edge.object];
   if(!ends.some(id=>connected.has(id)&&['person','project'].includes(nodeMap.get(id)?.type)))continue;
   selected.set(edge.id,edge);
   for(const id of ends){const node=nodeMap.get(id);if(['person','project'].includes(node?.type)&&!node.ambiguous)next.add(id);}
  }
  connected=next;
 }
 const edges=[...selected.values()],ids=new Set(edges.flatMap(e=>[e.subject,e.object]));
 const ambiguous=targets.filter(n=>n.ambiguous).map(n=>({name:n.name,scope:n.scope}));
 return {nodes:graph.nodes.filter(n=>ids.has(n.id)),edges,pronounCandidates:pronoun?targets.map(n=>({name:n.name,scope:n.scope})):[],needsClarification:pronoun||ambiguous.length>0,ambiguous};
}

export function relationshipPrompt(lookup){
 if(!lookup.edges.length)return '';
 return '\n【人物关系与关联事件背景：仅用户已确认事实】'+JSON.stringify(lookup)+
 '\n每条边都有原话、来源和记录时间；只说明用户明确说过的关系，不代表推断出的新事实。recordedAt 是记录时间，不一定是事件时间。historical/negated/newerSources 保留关系变化，不能把旧关系当当前关系。needsClarification 为 true 时先自然确认指代或同名人物；代词候选不是已确定身份，不能直接断言“他就是某人”。同名不同 scope 不能合并，scope 只是区分线索。连接路径仅用来找相关原话，不推出亲密度、立场、人格或动机。实际引用某条事实时使用对应来源标记，不编造来源；若未附带该来源原话，不据此作具体断言。';
}
