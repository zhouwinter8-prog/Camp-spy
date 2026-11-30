import {readFileSync} from 'node:fs';import {createRequire} from 'node:module';import {legalNotice} from '../release-policy.mjs';
const require=createRequire(import.meta.url);const config=require('../miniprogram/config.js');
const project=JSON.parse(readFileSync(new URL('../miniprogram/project.config.json',import.meta.url)));
const checks=[
 {item:'小程序AppID格式',ok:/^wx[a-f0-9]{16}$/.test(project.appid),note:'格式通过不代表账号归属或微信登录已验证'},
 {item:'服务端AppID一致',ok:process.env.WECHAT_APP_ID===project.appid},
 {item:'服务端AppSecret已配置',ok:!!process.env.WECHAT_APP_SECRET},
 {item:'正式HTTPS接口已配置',ok:/^https:\/\//.test(config.apiBase)&&!config.apiBase.includes('example.com'),note:'证书、合法域名和实际部署仍需验收'},
 {item:'开发邀请码登录关闭',ok:process.env.MINI_ALLOW_INVITE_LOGIN!=='true'&&!config.allowInviteLogin},
 {item:'正式工程未使用本机开发开关',ok:config.environment!=='development'&&!config.allowLocalHttp&&project.setting.urlCheck!==false},
 {item:'主体、联系方式、地域已填写',ok:!!(process.env.OPERATOR_NAME&&process.env.PRIVACY_CONTACT&&process.env.HOSTING_REGION),note:'仍需核验真实性和数据流'},
 ...legalNotice().blockers.map(item=>({item,ok:false,note:'未核验/未完成；不能据代码测试推定通过'}))
];
console.log(JSON.stringify({checkedAt:'2026-11-23',publicReleaseReady:false,checks,scope:'本地代码与配置检查，不是律师意见、认证或监管审核结论'},null,2));
process.exitCode=1;
