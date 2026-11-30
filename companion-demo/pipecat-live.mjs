import { WebSocketServer } from 'ws';
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { isAllowedNativeOrigin, normalizeApiPath } from './mobile-api.mjs';

const bundledPython = fileURLToPath(new URL('./vendor/chattts-runtime/Scripts/python.exe', import.meta.url));

export function resolvePipecatPython({ configured = process.env.PIPECAT_PYTHON, bundled = bundledPython, exists = existsSync, fallback = 'python' } = {}) {
  return configured || (exists(bundled) ? bundled : fallback);
}

export function isAllowedPipecatOrigin(origin, port) {
  const allowed=[`http://127.0.0.1:${port}`,`http://localhost:${port}`,'http://127.0.0.1:3015','http://localhost:3015','http://127.0.0.1:8081','http://localhost:8081'];
  return isAllowedNativeOrigin(origin,allowed);
}

export function attachPipecat(server,{port,voice,settings}) {
  const wss=new WebSocketServer({noServer:true,maxPayload:8192});
  let session;
  const installed=()=>existsSync(new URL('./vendor/pipecat/pipecat/audio/vad/data/silero_vad.onnx',import.meta.url));
  const status=()=>({installed:installed(),active:!!session,engine:'Pipecat 1.16.0 + Silero VAD',transport:'本机 WebSocket · PCM 16kHz',asr:process.env.COMPANION_ASR_MODE==='iflytek'&&process.env.IFLYTEK_APP_ID&&process.env.IFLYTEK_API_KEY&&process.env.IFLYTEK_API_SECRET?'讯飞云端流式听写':'本地语音识别',asrFallback:'Whisper / SenseVoice 本地识别',...settings.get(),voice:voice.status().ready,local:true});
  // 上一通还没清理干净时不再直接拒绝新连接：本地单人演示里“新的一通优先”，
  // 否则用户挂了再打会拿到 503，前端只看到“连不上 WebSocket”。
  const disposePrevious = reason => {
    const previous = session;
    if(!previous)return;
    console.error('[pipecat] replacing previous call:', reason);
    try{previous.ws.terminate();}catch{}
    try{previous.dispose?.();}catch{}
    if(session===previous)session=null;
  };
  server.on('upgrade',(req,socket,head)=>{
    if(normalizeApiPath(new URL(req.url,`http://127.0.0.1:${port}`).pathname)!=='/api/call/live'||![`127.0.0.1:${port}`,`localhost:${port}`].includes(req.headers.host)||!isAllowedPipecatOrigin(req.headers.origin,port)) {socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n');return;}
    if(!installed()||!voice.status().ready){
      // 通话连不上时最容易误判成“网络问题”，这里把真实原因写到服务端日志。
      console.error('[pipecat] upgrade rejected:', !installed()?'未安装 Pipecat/Silero':'本地语音识别未就绪');
      socket.end('HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\n\r\n');return;
    }
    if(session && process.env.PIPECAT_REJECT_BUSY==='true'){
      wss.handleUpgrade(req,socket,head,ws=>{ws.send(JSON.stringify({type:'error',error:'当前有测试者正在通话，请稍后再试。'}));ws.close(1013,'通话忙碌');});
      return;
    }
    disposePrevious('new connection');
    wss.handleUpgrade(req,socket,head,ws=>wss.emit('connection',ws,req));
  });
  wss.on('connection',ws=>{
    if(session)disposePrevious('connection handler');
    const child=spawn(resolvePipecatPython(),['-u',fileURLToPath(new URL('./scripts/pipecat-live-worker.py',import.meta.url)),JSON.stringify(settings.get())],{windowsHide:true,stdio:['pipe','pipe','pipe'],env:{...process.env,COMPANION_ASR_MODE:process.env.COMPANION_ASR_MODE||'local'}});
    const current={ws,child};session=current;
    let buffer='',turn=0,closed=false,ready=false,frames=0,totalFrames=0,window=Date.now();
    const send=data=>{if(ws.readyState===1)ws.send(JSON.stringify(data));};
    function stop(){if(closed)return;closed=true;turn++;child.kill();clearTimeout(boot);clearInterval(heartbeat);if(session===current)session=null;}
    current.dispose=stop;
    const boot=setTimeout(()=>{if(!ready){send({type:'error',error:'Pipecat 加载超时'});ws.close();}},30000);
    const heartbeat=setInterval(()=>{if(!current.alive){ws.terminate();return;}current.alive=false;ws.ping();},15000);current.alive=true;
    ws.on('pong',()=>{current.alive=true;});
    child.stdout.setEncoding('utf8');child.stderr.setEncoding('utf8');
    child.stderr.on('data',chunk=>{const text=String(chunk);if(/error|traceback|exception|failed|CUDA|out of memory/i.test(text))console.error('[pipecat-worker]',text.trim().slice(0,600));});
    child.stdin.on('error',()=>{});
    child.stdout.on('data',chunk=>{
      buffer+=chunk;let end;
      while((end=buffer.indexOf('\n'))>=0){const line=buffer.slice(0,end);buffer=buffer.slice(end+1);let event;try{event=JSON.parse(line);}catch{continue;}
        if(event.type==='ready'){ready=true;clearTimeout(boot);send(event);}
        else if(event.type==='speech-start'){turn++;send({type:'speech-start',turn});}
        else if(event.type==='turn'){
          const version=turn;send({type:'transcribing',turn:version});
          // Cancellation leaves the shared local ASR alive; stale results are ignored.
          const audio=Buffer.from(event.audio,'base64');
          const attempt=async()=>{
            for(let i=0;i<100&&voice.status().busy;i++){if(closed||version!==turn)return;await new Promise(r=>setTimeout(r,100));}
            if(closed||version!==turn)return;
            let result;
            if(process.env.COMPANION_ASR_MODE==='iflytek'&&process.env.IFLYTEK_APP_ID&&process.env.IFLYTEK_API_KEY&&process.env.IFLYTEK_API_SECRET){
              try {
                const {transcribeIflytekPcm}=await import('./iflytek-iat.mjs');
                result=await transcribeIflytekPcm(audio,{appId:process.env.IFLYTEK_APP_ID,apiKey:process.env.IFLYTEK_API_KEY,apiSecret:process.env.IFLYTEK_API_SECRET});
              } catch {
                result=await voice.transcribe(audio);
                result={...result,provider:'local-fallback'};
              }
            }else result=await voice.transcribe(audio);
            if(!closed&&version===turn)send({type:'transcript',turn:version,text:result.text,emotion:result.emotion});
          };
          void attempt().catch(()=>{if(!closed&&version===turn)send({type:'error',error:'本地语音识别暂不可用，请重试。'});});
        }else if(event.type==='error'||event.type==='speech-ignored')send(event);
      }
    });
    ws.on('message',(data,binary)=>{
      if(Date.now()-window>1000){window=Date.now();frames=0;}
      if(++frames>80||child.stdin.writableLength>128000){ws.close(1008,'音频发送过快');return;}
      if(binary){if(!ready||data.length!==1024){ws.close(1008,'无效音频帧');return;}totalFrames++;if(totalFrames%31===0)send({type:'input-status',frames:totalFrames});child.stdin.write(JSON.stringify({type:'audio',audio:data.toString('base64')})+'\n');}
      else{try{const input=JSON.parse(data.toString());if(input.type==='mute'){turn++;child.stdin.write(JSON.stringify({type:'mute',muted:!!input.muted})+'\n');}else if(input.type==='playback')child.stdin.write(JSON.stringify({type:'playback',active:!!input.active})+'\n');else if(input.type==='interruption-profile'&&['speaker','headphones','manual'].includes(input.profile))child.stdin.write(JSON.stringify({type:'interruption-profile',profile:input.profile})+'\n');else if(input.type==='force-listen')child.stdin.write('{"type":"force-listen"}\n');else if(input.type==='finish')child.stdin.write('{"type":"finish"}\n');else throw Error();}catch{ws.close(1008,'无效控制消息');}}
    });
    ws.on('close',(code,reason)=>{console.error('[pipecat] call closed',code,String(reason||''));stop();});ws.on('error',stop);child.on('error',()=>{send({type:'error',error:'无法启动 Pipecat Python 服务'});ws.close();});
    child.on('close',()=>{if(!closed){send({type:'error',error:'Pipecat 音频服务已停止'});ws.close();}stop();});
  });
  return {status,close(){session?.ws.close();session?.child.kill();wss.close();}};
}
