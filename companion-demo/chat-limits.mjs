export const QUOTA_MESSAGE='今天的聊天额度用完了，日记和小目标仍可使用。';
export function positiveLimit(value,fallback){const n=Number(value);return Number.isInteger(n)&&n>0?n:fallback;}
export function createChatQuota(db,{daily=30,now=()=>new Date()}={}){
 db.exec('CREATE TABLE IF NOT EXISTS chat_daily_quota(day TEXT PRIMARY KEY,used INTEGER NOT NULL)');
 return {reserve(){
  const day=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'}).format(now());
  const row=db.prepare('INSERT INTO chat_daily_quota VALUES(?,1) ON CONFLICT(day) DO UPDATE SET used=used+1 WHERE used<? RETURNING used').get(day,daily);
  return row?{allowed:true,remaining:daily-row.used}:{allowed:false,remaining:0};
 }};
}
