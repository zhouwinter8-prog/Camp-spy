const api=require('../../utils/xiaoj-api');
const cloud=require('../../utils/cloud');
function enter(){const app=getApp();const path=app.globalData.returnPath||'/pages/index/index';app.globalData.returnPath='';if(['/pages/index/index','/pages/xiaoli/index','/pages/record/index'].includes(path))wx.switchTab({url:path});else wx.reLaunch({url:path});}
Page({data:{busy:false,legal:null,error:'',privacyConsent:false,aiConsent:false},
 onLoad(options){this.loadLegal();if(api.session()&&!(options&&options.authorize))enter();},
 async loadLegal(){try{this.setData({legal:await api.request('/mini/legal','GET',undefined,true),error:''});}catch(e){this.setData({error:e.message});}},
 privacy(e){this.setData({privacyConsent:e.detail.value.includes('yes')});},ai(e){this.setData({aiConsent:e.detail.value.includes('yes')});},
 async onWeappLogin(){if(this.data.busy)return;if(!this.data.legal){await this.loadLegal();if(!this.data.legal)return;}if(!this.data.privacyConsent){this.setData({error:'请阅读并勾选同意测试数据说明'});return;}
 if(typeof wx.showModal!=='function'||wx.showModal.__wbStub){this.setData({error:'请在微信开发者工具或真机完成授权登录'});return;}this.setData({busy:true,error:''});try{const c=await new Promise(resolve=>wx.showModal({title:'开发测试范围',content:'当前仅开放成年人开发测试。请确认你已满18周岁。',confirmText:'已满18岁',cancelText:'暂不登录',success:resolve,fail:()=>resolve({confirm:false})}));if(!c.confirm)return;
 await cloud.signInWithWechat({policyVersion:this.data.legal.version,privacyConsent:true,aiConsent:this.data.aiConsent,ageGroup:'adult'});enter();}catch(e){this.setData({error:e.message});}finally{this.setData({busy:false});}},
 onGuestLogin(){if(!this.data.busy)enter();}
});
