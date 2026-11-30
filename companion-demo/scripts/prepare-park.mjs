import {cpSync,existsSync} from 'node:fs';
import {resolve} from 'node:path';
const source=resolve('miniprogram-park'),target=resolve('.mini-dev');
if(!existsSync(source))throw new Error('Missing park source');
cpSync(source,target,{recursive:true,filter:path=>!path.split(/[\\/]/).some(part=>part.startsWith('.wbapp_'))});
console.log('已准备17页面云端工程：'+target+'；请在微信开发者工具重新编译。');
