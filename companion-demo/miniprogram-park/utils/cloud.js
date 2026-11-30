// Alibaba authentication bridge. Park progress remains account-scoped on this device.
const api=require('./xiaoj-api');
const listeners=[];
function notify(){const s=api.session();listeners.slice().forEach(fn=>fn(s?s.user:null));}
module.exports={cloud:null,initError:null,isAvailable:()=>typeof wx.request==='function',
 signInWithWechat:async agreement=>{const s=await api.login('',false,agreement);notify();return s.user;},
 getCurrentUser:async()=>{const s=api.session();return s?s.user:null;},
 signOut:async()=>{try{if(api.session())await api.request('/mini/logout','POST',{});}finally{api.clearSession();notify();}},
 subscribeAuthState:fn=>{listeners.push(fn);const s=api.session();fn(s?s.user:null);return()=>{const i=listeners.indexOf(fn);if(i>=0)listeners.splice(i,1);};},
 dbPull:async()=>null,dbUpsert:async()=>{throw new Error('成长数据暂仅保存在当前设备');},
 getRuntimeInfo:()=>({endpoint:api.config.apiBase,dataSync:false})};
