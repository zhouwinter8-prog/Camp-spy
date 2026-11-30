export const PRIVACY_VERSION='trial-notice-20261124-v2';
export function validateAgreement(input,{allowYouth=false}={}){
 if(!input||typeof input!=='object'||Array.isArray(input))throw Object.assign(new Error('登录请求格式错误'),{status:400});
 if(input.policyVersion!==PRIVACY_VERSION||input.privacyConsent!==true)throw Object.assign(new Error('请先阅读并明确同意当前测试数据说明'),{status:403});
 if(input.ageGroup!=='adult'&&(!allowYouth||!['minor14','under14'].includes(input.ageGroup)))throw Object.assign(new Error('未成年人保护及监护人流程尚未完成，暂不开放真实未成年人试用'),{status:403});
 return {version:PRIVACY_VERSION,privacy:true,ai:input.aiConsent===true,ageGroup:input.ageGroup};
}
export function legalNotice(env=process.env){return {
 version:PRIVACY_VERSION,draft:true,publicReleaseReady:false,
 operator:env.OPERATOR_NAME||'尚未配置',contact:env.PRIVACY_CONTACT||'尚未配置',hostingRegion:env.HOSTING_REGION||'尚未配置',
 notice:'开发测试说明，尚不构成可上线的完整隐私政策。小棘是人工智能，不是真人，不提供医疗诊断或紧急救援服务。登录会处理微信提供的身份标识、业务账号与授权记录；微信会话密钥不返回客户端。你主动提交的聊天、记忆、心情日记和目标会保存在测试服务器；相关聊天上下文会在你单独同意后发送给已配置模型服务，后台记忆提取也会调用该模型。日记默认不提供给模型。当前未设定正式保存期限，主体、联系方式、地域、数据权利与备份清理流程尚待完善，请勿提交真实敏感信息。可以撤回模型处理同意并退出；退出不等于删除记录，完整账号注销仍待实现。未成年人技术保护流程已提供，年龄及监护关系核验服务、完整内容审核和风险提醒送达尚未接入验收，暂不开放真实未成年人试用。',
 blockers:['主体及正式隐私文本未核验','可信年龄及监护核验接入、未成年人保护真实验收未完成','内容审核与应急联系人流程未验收','安全评估及备案登记未核验','账号注销、全量删除与备份清理未完成','生产HTTPS及渗透测试未验收']
};}
export function createLimiter({limit=60,windowMs=60000,now=()=>Date.now()}={}){const buckets=new Map();return {take(key){const time=now();for(const [k,v]of buckets)if(v.until<=time)buckets.delete(k);let item=buckets.get(key);if(!item){if(buckets.size>=2000)return false;item={count:0,until:time+windowMs};buckets.set(key,item);}return ++item.count<=limit;}};}
