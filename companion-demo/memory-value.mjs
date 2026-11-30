// Lightweight admission policy, not an implementation of a research framework.
export function memoryValue(fact, {context=''}={}) {
  const text=fact.evidence;
  const recurring=/每当|每次|经常|通常|习惯|一直|长期|压力大时|难过时|紧张时/.test(text);
  const explicit=/记住|记下|以后叫我|请叫我/.test(text+' '+context);
  const lifetime=['temporary','phase','durable','unknown'].includes(fact.lifetime)?fact.lifetime:'unknown';
  const oneOff=/^(?:我)?今天(?:早上|中午|晚上)?喝了(?:一杯|点|一些)?(?:咖啡|茶|奶茶|牛奶|水)[。！!]*$/.test(text);
  const archiveOnly=!explicit&&!recurring&&(oneOff||lifetime==='temporary'||fact.value==='archive');
  // Accept a deadline only if the exact date and an explicit end marker are quoted.
  const match=text.match(/(?:截至|截止到?|直到|有效至|到)\s*(\d{4}-\d{2}-\d{2})/);
  let expiresAt=null;
  if(lifetime==='phase'&&match){
    const date=Date.parse(match[1]+'T00:00:00Z');
    if(Number.isFinite(date)&&new Date(date).toISOString().slice(0,10)===match[1])expiresAt=new Date(date+86400000).toISOString();
  }
  return {lifetime:recurring?'durable':lifetime,archiveOnly,expiresAt};
}
