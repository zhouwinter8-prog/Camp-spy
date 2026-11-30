import {randomBytes, randomUUID, timingSafeEqual} from 'node:crypto';
import {existsSync, readFileSync, writeFileSync, mkdirSync} from 'node:fs';
const directory='.trial'; mkdirSync(directory,{recursive:true});
const file=directory+'/users.json';
export function readUsers(){return existsSync(file)?JSON.parse(readFileSync(file,'utf8')):[];}
export function createUser(label){const users=readUsers();const user={id:randomUUID(),label,code:randomBytes(18).toString('base64url'),enabled:true};users.push(user);writeFileSync(file,JSON.stringify(users,null,2));return user;}
export function matchUser(code){const supplied=Buffer.from(code);return readUsers().find(u=>{const expected=Buffer.from(u.code);return u.enabled&&supplied.length===expected.length&&timingSafeEqual(supplied,expected);});}
if(!existsSync(file))for(let i=1;i<=5;i++)createUser(`测试者${i}`);
