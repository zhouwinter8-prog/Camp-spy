import {execFileSync} from 'node:child_process';import{readFileSync,existsSync}from'node:fs';
const git=args=>execFileSync('git',args,{encoding:'utf8',maxBuffer:30*1024*1024});
const files=git(['diff','--cached','--name-only','--diff-filter=ACMR','-z']).split('\0').filter(Boolean);
const needles=new Set();
const add=value=>{if(typeof value==='string'&&value.length>12)needles.add(value);};
for(const [key,value]of Object.entries(process.env))if(/KEY|TOKEN|SECRET|PASSWORD/.test(key))add(value);
if(existsSync('.env'))for(const line of readFileSync('.env','utf8').split(/\r?\n/)){const m=line.match(/^\s*([A-Z_][A-Z_0-9]*)\s*=\s*(.*?)\s*$/);if(m&&/KEY|TOKEN|SECRET|PASSWORD/.test(m[1]))add(m[2].replace(/^['"]|['"]$/g,''));}
if(existsSync('.trial/users.json'))for(const user of JSON.parse(readFileSync('.trial/users.json','utf8')))add(user.code);
if(existsSync('.trial/access-code.txt'))add(readFileSync('.trial/access-code.txt','utf8').trim());
const findings=[];
for(const path of files){
 if(/(^|\/)(\.trial|data|datasets|models|vendor|node_modules|\.tools|\.expo)(\/|$)|(^|\/)\.env(?:\.|$)|\.(sqlite.*|db|pem|key|p12|pfx|zip|log|raw|wav|mp3)$/i.test(path)&&!path.endsWith('.env.example')){findings.push({path,reason:'runtime or private file'});continue;}
 const content=git(['show',':'+path]);
 if([...needles].some(secret=>content.includes(secret))||/https:\/\/api\.day\.app\/[a-zA-Z0-9]{15,}/.test(content)||/\bsk-[A-Za-z0-9_-]{24,}\b/.test(content)||/-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----/.test(content))findings.push({path,reason:'possible credential'});
}
console.log(JSON.stringify({filesScanned:files.length,passed:findings.length===0,findings},null,2));if(findings.length)process.exitCode=1;
