import {randomUUID} from 'node:crypto';
export const eventMemoryInfo={version:'light-events-v1',references:['https://github.com/getzep/graphiti','https://github.com/langchain-ai/langmem'],externalFrameworkInstalled:false};
const anchors=/汇报|面试|考试|答辩|演出|比赛|旅行/g;
export function eventMention(text){
 const value=String(text).trim();
 if(/[？?]|如果|假如|也许|可能|故事|扮演|帮我写|代写/.test(value))return null;
 if(/还没|没有(?:结束|完成|取消)|不取消/.test(value))return null;
 if(/(?:朋友|同事|同学|他|她).{0,8}(?:汇报|面试|考试|答辩|演出|比赛|旅行)/.test(value)&&! /我(?:的)?(?:汇报|面试|考试|答辩|演出|比赛|旅行)/.test(value))return null;
 const matches=[...new Set(value.match(anchors)||[])];if(matches.length!==1)return null;
 const anchor=matches[0];
 let stage;
 if(/取消了|不去了|不参加了/.test(value))stage='cancelled';
 else if(/结束了|完成了|做完了|考完了|面完了|比完了|已经结束|已经完成/.test(value))stage='completed';
 else if(/正在|进行中|练习|排练|准备中|准备好了/.test(value))stage='active';
 else if(/要|准备|打算|计划|周[一二三四五六日天]|明天|后天|下周/.test(value))stage='planned';
 else return null;
 const named=value.match(new RegExp(`([\\p{Script=Han}A-Za-z0-9]{2,12}项目)${anchor}`,'u'));
 return {anchor,title:named?named[1]+anchor:anchor,stage,explicitContinuation:/那场|那次|这场|这次|之前|继续|还是/.test(value)};
}

export function createEventMemory(db,{source,enabled}){
 db.exec(`CREATE TABLE IF NOT EXISTS companion_events(id TEXT PRIMARY KEY,title TEXT NOT NULL,anchor TEXT NOT NULL,policy TEXT NOT NULL DEFAULT 'natural',created_at TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS companion_event_updates(source TEXT PRIMARY KEY,event_id TEXT NOT NULL,stage TEXT NOT NULL,evidence TEXT NOT NULL,recorded_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS event_updates_event ON companion_event_updates(event_id);`);
 function validUpdates(id){return db.prepare('SELECT * FROM companion_event_updates WHERE event_id=? ORDER BY recorded_at,rowid').all(id).filter(row=>source(row.source));}
 function list(){return db.prepare('SELECT * FROM companion_events ORDER BY created_at DESC LIMIT 100').all().flatMap(event=>{
  const updates=validUpdates(event.id);if(!updates.length)return [];
  return [{...event,stage:updates.at(-1).stage,updates:updates.map(update=>({...update,quote:source(update.source).quote,recordedAt:source(update.source).recordedAt}))}];
 });}
 function record(row){
  if(row.role!=='user'||!row.time_known||!source(row.id)||db.prepare('SELECT 1 FROM companion_event_updates WHERE source=?').get(row.id))return;
  const mention=eventMention(row.content);if(!mention)return;
  const candidates=list().filter(e=>e.anchor===mention.anchor&&!['completed','cancelled'].includes(e.stage));
  let event;
  if(mention.stage==='planned'&&!mention.explicitContinuation)event=null;
  else if(candidates.length===1&&(mention.title===mention.anchor||mention.title===candidates[0].title))event=candidates[0];
  // A vague completion cannot decide between several active events.
  if(!event&&candidates.length>1&&mention.title===mention.anchor)return;
  if(!event&&mention.title!==mention.anchor&&!(mention.stage==='planned'&&!mention.explicitContinuation)){const named=candidates.filter(e=>e.title===mention.title);if(named.length===1)event=named[0];}
  const id=event?.id||randomUUID();
  if(!event)db.prepare('INSERT INTO companion_events VALUES(?,?,?,?,?)').run(id,mention.title,mention.anchor,'natural',row.created_at);
  db.prepare('INSERT INTO companion_event_updates VALUES(?,?,?,?,?)').run(row.id,id,mention.stage,row.content,row.created_at);
 }
 function allowsSource(id,query=''){
  const event=db.prepare('SELECT e.* FROM companion_events e JOIN companion_event_updates u ON u.event_id=e.id WHERE u.source=?').get(id);
  return !event||event.policy==='natural'||(event.policy==='on_mention'&&String(query).includes(event.anchor));
 }
 function allowsText(text,query=''){
  const value=String(text);
  return !db.prepare("SELECT e.anchor,e.policy,u.evidence FROM companion_events e JOIN companion_event_updates u ON u.event_id=e.id WHERE e.policy!='natural'").all().some(e=>(value.includes(e.evidence)||(value.length>=6&&e.evidence.includes(value)&&value.includes(e.anchor)))&&(e.policy==='never'||!String(query).includes(e.anchor)));
 }
 function lookup(query){
  if(!enabled())return [];
  const hits=list().filter(e=>String(query).includes(e.anchor)&&e.policy!=='never');
  const counts=new Map();for(const hit of hits)counts.set(hit.anchor,(counts.get(hit.anchor)||0)+1);
  return hits.slice(0,3).map(event=>({...event,ambiguous:counts.get(event.anchor)>1&&!String(query).includes(event.title!==event.anchor?event.title:'\0')}));
 }
 return {record,list,lookup,allowsSource,allowsText,
  policy(id,value){if(!['natural','on_mention','never'].includes(value))throw Error('无效提及权限');const result=db.prepare('UPDATE companion_events SET policy=? WHERE id=?').run(value,id);if(!result.changes)throw Error('事件已不存在');},
  removeSource(id){db.prepare('DELETE FROM companion_event_updates WHERE source=?').run(id);db.exec('DELETE FROM companion_events WHERE id NOT IN (SELECT event_id FROM companion_event_updates)');},
  prune(){db.exec('DELETE FROM companion_event_updates WHERE source NOT IN (SELECT id FROM utterances); DELETE FROM companion_events WHERE id NOT IN (SELECT event_id FROM companion_event_updates)');}
 };
}
export function eventMemoryPrompt(events,sources){
 const selected=events.flatMap(event=>{
  const updates=event.updates.filter(update=>sources.some(s=>s.id===update.source));
  return updates.length?[{id:event.id,title:event.title,stage:updates.at(-1).stage,policy:event.policy,ambiguous:event.ambiguous,updates:updates.map(update=>({source:update.source,ref:sources.find(s=>s.id===update.source).ref,stage:update.stage,quote:update.quote,recordedAt:update.recordedAt}))}]:[];
 });
 return selected.length?'\n【事件记忆】'+JSON.stringify(selected)+'\n仅用已提供原话连接准备、进展和结束，不推断结果好坏。ambiguous=true 时先确认是否同一件事，不把同类事件合并。记录时间不等于事件发生时间；没有明确依据不要说“前几天”。用户说别催就不催，只在当前话题相关时接住一个细节，不主动追问结果。不声称已设提醒或后台跟进。引用实际使用的来源标记。':'';
}
