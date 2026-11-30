import {readUsers,createUser} from './trial-users.mjs';
import {mkdirSync,writeFileSync} from 'node:fs';
if(process.argv[2]==='create')createUser(process.argv[3]||'新测试者');
mkdirSync('.trial/invitations',{recursive:true});
for(const [index,user] of readUsers().entries()){
  if(!user.enabled)continue;
  writeFileSync(`.trial/invitations/tester-${index+1}.txt`,`${user.label}\n独立邀请码：${user.code}\n请勿与其他人共用。网址见站点管理员提供的当前 HTTPS 链接。\n聊天与记忆保存于此测试账号；日记、待办、成长和本地录音仅保存在当前浏览器的账号空间，尚无跨设备同步。\n当前只开放文字试用。\n`);
}
console.log('Individual invitations written to .trial/invitations; no secrets printed.');
