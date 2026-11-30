import {readdirSync}from'node:fs';
export const realtimeDefaults = {turnDetection:'smart',interruptionProfile:'speaker',confidence:.7,startMs:160,stopMs:650,minVolume:.5,maxTurnSeconds:22,prerollMs:384};
export function validateRealtime(input){
 if(!input||typeof input!=='object'||Array.isArray(input))throw Error('无效通话配置');
 if(Object.keys(input).some(key=>!Object.hasOwn(realtimeDefaults,key)))throw Error('包含尚未接入或未知的通话选项');
 const config={...realtimeDefaults,...input};
 if(!['speaker','headphones','manual'].includes(config.interruptionProfile))throw Error('请选择外放、耳机或手动打断');
 if(!['smart','silence'].includes(config.turnDetection))throw Error('请选择智能轮次或固定停顿');
 for(const[key,min,max]of[['confidence',.5,.95],['startMs',80,500],['stopMs',300,1500],['minVolume',.1,.9],['maxTurnSeconds',5,30],['prerollMs',192,768]]){
  if(typeof config[key]!=='number'||!Number.isFinite(config[key])||config[key]<min||config[key]>max)throw Error('通话参数超出范围：'+key);
  if(!['confidence','minVolume'].includes(key)&&!Number.isInteger(config[key]))throw Error('时间参数必须为整数');
 }
 return config;
}
export function createRealtimeConfig(db,{env=process.env}={}){
 db.exec('CREATE TABLE IF NOT EXISTS realtime_config(id INTEGER PRIMARY KEY CHECK(id=1),content TEXT NOT NULL)');
 const get=()=>{const row=db.prepare('SELECT content FROM realtime_config WHERE id=1').get();return row?validateRealtime(JSON.parse(row.content)):{...realtimeDefaults};};
 const capabilities=()=>[
  {id:'voice',name:'自然语音与开口打断',state:'已接入',detail:'Pipecat / Silero 持续收音，本地 Whisper、逐句播报、取消生成与旧回复过滤。'},
  {id:'smart',name:'智能轮次判断',state:'已接入',detail:'本机 Smart Turn v3.2；可切换固定停顿。短暂停顿时允许用户继续说。'},
  {id:'agents',name:'多专家并联与切换',state:'部分接入',detail:'记忆与安全专家本机并联；按需调用教练、会议、故事、接待能力。Pipecat 跨进程 WorkerBus 专家部署尚未迁移。'},
  {id:'vision',name:'图像与视频理解',state:'部分接入',detail:'DeepSeek Flash 图片和3张视频关键帧；尚无连续摄像头流或原生完整视频理解。'},
  {id:'flows',name:'结构化对话',state:'部分接入',detail:'本机持久步骤与返回/重来已接入；官方 Pipecat Flows 适配器已安装，尚未替换现有流程。'},
  {id:'story',name:'互动故事与生成媒体',state:'部分接入',detail:'文字故事、分支与语音已接入；生成图片、视频或数字人需要选定服务和专用适配。'},
  {id:'business',name:'业务接待与工具执行',state:'部分接入',detail:'支持模拟需求接待和核对；CRM、工单、预约、支付等外部系统尚未连接。'},
  {id:'webrtc',name:'WebRTC / 官方客户端 SDK',state:'待配置（需适配）',detail:'当前使用本机 WebSocket；SmallWebRTC、RTVI 客户端及信令服务尚未接入页面。'},
  {id:'streamingSTT',name:'云端流式语音识别',state:'待配置（需账号与适配）',detail:'本地 Whisper 当前可用；Deepgram 等流式服务需要相应账号，不会自动把录音改发云端。',credentials:{DEEPGRAM_API_KEY:!!env.DEEPGRAM_API_KEY}},
  {id:'cloudTTS',name:'云端自然音色',state:'待配置（需账号与适配）',detail:'本机中文音色当前可用；Cartesia / ElevenLabs 需相应账号和音色配置。',credentials:{CARTESIA_API_KEY:!!env.CARTESIA_API_KEY,ELEVENLABS_API_KEY:!!env.ELEVENLABS_API_KEY}},
  {id:'phone',name:'真实电话与 SIP',state:'待配置（需账号与适配）',detail:'Twilio / Telnyx / Daily 等需电话服务账号、号码、回调地址；当前网页通话不是拨打电话。',credentials:{TWILIO_ACCOUNT_SID:!!env.TWILIO_ACCOUNT_SID,TELNYX_API_KEY:!!env.TELNYX_API_KEY,DAILY_API_KEY:!!env.DAILY_API_KEY}},
  {id:'hardware',name:'硬件、移动端与后台运行',state:'待配置（需设备与部署）',detail:'官方有 ESP32、移动端客户端；当前 Demo 尚未连硬件，也不支持浏览器后台持续通话。'},
  {id:'cloud',name:'分布式专家与生产托管',state:'待配置（需部署）',detail:'尚未部署外部专家侧车、Pipecat Cloud 或生产身份认证；本机服务不对外暴露。'}
 ];
 const adapters=()=>{try{return readdirSync(new URL('./vendor/pipecat/pipecat/services/',import.meta.url),{withFileTypes:true}).filter(entry=>entry.isDirectory()&&!entry.name.startsWith('_')).map(entry=>entry.name).sort();}catch{return[];}};
 return{get,save(input){const config=validateRealtime(input);db.prepare('INSERT OR REPLACE INTO realtime_config VALUES(1,?)').run(JSON.stringify(config));return config;},catalog(){return{version:'1.16.0',deploymentProfile:{id:'deepseek-local',label:'DeepSeek + 本地能力',additionalServices:'待配置，未启用'},settings:get(),capabilities:capabilities(),adapters:adapters(),transport:'本机 WebSocket',stt:'本地 Whisper base',tts:'ChatTTS 本地音色 / 系统音色（就绪状态见通话区）',llm:'当前配置的通用大模型 API'};}};
}
