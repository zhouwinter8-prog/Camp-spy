import {existsSync,readFileSync,readdirSync,mkdirSync,writeFileSync,copyFileSync} from 'node:fs';
import {resolve,join,dirname} from 'node:path';import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';import {spawn} from 'node:child_process';
import {PRIVACY_VERSION} from '../release-policy.mjs';
const root=fileURLToPath(new URL('../',import.meta.url));const require=createRequire(import.meta.url);
export function devtoolsPath(env=process.env){
 const candidates=[env.WECHAT_DEVTOOLS_PATH,join(root,'.tools','wechat-devtools','cli.bat'),env.ProgramFiles&&join(env.ProgramFiles,'Tencent','微信web开发者工具','cli.bat'),env['ProgramFiles(x86)']&&join(env['ProgramFiles(x86)'],'Tencent','微信web开发者工具','cli.bat'),'/Applications/wechatwebdevtools.app/Contents/MacOS/cli'].filter(Boolean);
 return candidates.find(p=>existsSync(p))||null;
}
export function prepareMiniDevelopment(destination=join(root,'.mini-dev'),{cloud=false}={}){
 const target=resolve(destination);
 if(target!==join(root,'.mini-dev'))throw new Error('只允许写入本项目 .mini-dev 开发目录');
 const source=join(root,'miniprogram');mkdirSync(target,{recursive:true});
 function copy(from,to){for(const item of readdirSync(from,{withFileTypes:true})){if(item.isDirectory()){mkdirSync(join(to,item.name),{recursive:true});copy(join(from,item.name),join(to,item.name));}else if(/\.(js|json|wxml|wxss|png|jpg)$/.test(item.name))copyFileSync(join(from,item.name),join(to,item.name));}}
 copy(source,target);
 if(!cloud)writeFileSync(join(target,'config.js'),"// Generated local-only development profile; never upload as a release.\nmodule.exports={apiBase:'http://127.0.0.1:3030',environment:'development',allowLocalHttp:true,allowInviteLogin:true};\n");
 const project=JSON.parse(readFileSync(join(target,'project.config.json'),'utf8'));project.projectname=cloud?'xiaoj-cloud-development':'xiaoj-local-development';project.setting.urlCheck=cloud;
 writeFileSync(join(target,'project.config.json'),JSON.stringify(project,null,2)+'\n');
 return target;
}
export function checkMiniEnvironment(){
 const project=JSON.parse(readFileSync(join(root,'miniprogram/project.config.json'),'utf8'));const config=require('../miniprogram/config.js');let ws=false;try{require('ws');ws=true;}catch{}
 return {node:process.versions.node,nodeReady:Number(process.versions.node.split('.')[0])>=24,backendDependenciesReady:ws,appIdConfigured:/^wx[a-f0-9]{16}$/.test(project.appid),wechatAppIdMatches:process.env.WECHAT_APP_ID===project.appid,wechatSecretConfigured:!!process.env.WECHAT_APP_SECRET,devtools:devtoolsPath(),sourceProject:join(root,'miniprogram'),localDevelopmentProject:join(root,'.mini-dev'),localGateway:'http://127.0.0.1:3030',formalEndpointConfigured:/^https:\/\//.test(config.apiBase)&&!config.apiBase.includes('example.com'),privacyVersion:PRIVACY_VERSION,publicReleaseReady:false};
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 if(process.argv.includes('--cloud')){console.log(JSON.stringify({prepared:prepareMiniDevelopment(join(root,'.mini-dev'),{cloud:true}),profile:'cloud',apiBase:require('../miniprogram/config.js').apiBase},null,2));}
 else if(process.argv.includes('--prepare')){console.log(JSON.stringify({prepared:prepareMiniDevelopment(),...checkMiniEnvironment()},null,2));}
 else if(process.argv.includes('--start')){
  const target=prepareMiniDevelopment();console.log('Local development only. Import into WeChat DevTools: '+target);console.log('Invitation files: .trial/invitations/. Do not use real minor or sensitive data.');
  const child=spawn(process.execPath,['--env-file-if-exists=.env','scripts/trial-gateway.mjs'],{cwd:root,windowsHide:true,env:{...process.env,TRIAL_GATEWAY_PORT:'3030',MINI_ALLOW_INVITE_LOGIN:'true',MINI_RELEASE_MODE:'false'},stdio:'inherit'});
  child.on('error',()=>{console.error('Local gateway could not start');process.exitCode=1;});child.on('exit',code=>process.exitCode=code||0);
  process.on('SIGINT',()=>child.kill());process.on('SIGTERM',()=>child.kill());
 }else{console.log(JSON.stringify(checkMiniEnvironment(),null,2));}
}
