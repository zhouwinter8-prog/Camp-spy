import {speechExpression,speechDelivery,normalizeSpeechExpression} from './speech-expression.js';
import {ChatTTSSpeaker} from './chattts-speaker.js';
import { voiceStyles,speechChunks } from './voice-call.js';
import { micError } from './voice-input.js';

// Audio starts sentence by sentence, without waiting for the complete LLM answer.
export class StreamingSpeaker {
  constructor({synth,voice,style,onSpeaking,onHeard,onSentenceStart}){Object.assign(this,{synth,voice,style,onSpeaking,onHeard,onSentenceStart});this.expressionHint='gentle';this.buffer='';this.queue=[];this.playing=false;this.cancelled=false;this.waiters=[];}
  push(delta){
    if(this.cancelled||this.error)return;this.buffer+=delta;
    let match;
    while((match=this.buffer.match(/^([\s\S]*?[。！？!?\n]|[\s\S]{80})/))){this.enqueue(match[1]);this.buffer=this.buffer.slice(match[1].length);}
  }
  enqueue(text){if(this.error)return;for(const sentence of speechChunks(text))this.queue.push({text:sentence,delivery:speechDelivery(sentence,this.expressionHint)});this.pump();}
  pump(){
    if(this.playing||this.cancelled)return;
    const item=this.queue.shift();if(!item){for(const resolve of this.waiters.splice(0))resolve();return;}const {text,delivery}=item;
    this.playing=true;
    const utterance=new SpeechSynthesisUtterance(text),preset=this.style;
    utterance.voice=this.voice;utterance.lang=this.voice.lang;utterance.rate=Math.max(.75,Math.min(1.15,preset.rate*delivery.rate));utterance.pitch=Math.max(.9,Math.min(1.15,preset.pitch*delivery.pitch));utterance.volume=.8;
    let settled=false;const done=()=>{if(settled)return;settled=true;clearTimeout(timer);this.playing=false;if(!this.cancelled)this.pump();};
    utterance.onstart=()=>{if(!this.cancelled){this.onSpeaking?.();this.onSentenceStart?.(text,delivery.expression);}};
    utterance.onend=()=>{if(!this.cancelled)this.onHeard?.(text);done();};utterance.onerror=()=>{if(!this.cancelled){this.error='本机语音播报失败，文字回复仍保留。';this.queue=[];this.buffer='';}done();};
    const timer=setTimeout(()=>{this.error='本机语音播报超时，文字回复仍保留。';this.queue=[];this.synth.cancel();done();},25000);
    this.timer=timer;this.synth.speak(utterance);
  }
  setExpressionHint(value){this.expressionHint=normalizeSpeechExpression(value);}
  async finish(){if(this.cancelled)return;this.enqueue(this.buffer);this.buffer='';if(this.playing||this.queue.length)await new Promise(resolve=>this.waiters.push(resolve));if(this.error&&!this.cancelled)throw Error(this.error);}
  cancel(){this.cancelled=true;this.buffer='';this.queue=[];clearTimeout(this.timer);this.synth.cancel();this.playing=false;for(const resolve of this.waiters.splice(0))resolve();}
}

export function initPipecatCall({onTurn,onActive,onStop,onExpression,beforeStart}){
  const $=id=>document.getElementById(id),synth=globalThis.speechSynthesis;
  const start=$('call-start'),end=$('call-end'),mute=$('call-mute'),interrupt=$('call-interrupt'),finish=$('call-finish'),style=$('call-style'),preview=$('call-preview');
  const interruption=$('call-interruption');const savedInterruption=localStorage.getItem('companion-call-interruption');if(interruption){interruption.value=['speaker','headphones','manual'].includes(savedInterruption)?savedInterruption:'speaker';interruption.onchange=()=>{localStorage.setItem('companion-call-interruption',interruption.value);if(socket?.readyState===1)socket.send(JSON.stringify({type:'interruption-profile',profile:interruption.value}));if(active)status(interruption.value==='manual'?'稳定播放中 · 想插话时点“打断，我来说”':'已更新打断方式');};}
  let ttsState={ready:false},ttsTimer;
  const voiceReady=()=>ttsState.ready;
  function playback(active){if(socket?.readyState===1)socket.send(JSON.stringify({type:'playback',active}));}
  let voice,active=false,muted=false,busy=false,disabled=false,phase='idle',generation=0,session=0,socket,stream,context,input,worklet,gain,speaker,timer,previewing=false,heard='',interrupted=false,destroyed=false,transcribingAt=0,lastAsrMs=null,replyMetrics=null,lastTimingText='';
  let sentFrames=0,receivedFrames=0,speechStarts=0,interruptions=0,ignoredSegments=0,lastMeter=0;
  function diagnostic(){const node=$('call-diagnostic');if(node?.closest?.('details')?.open===false)return;if(node)node.textContent=`本机收音 ${sentFrames} 帧 · 服务收到 ${receivedFrames} 帧 · 检测到人声 ${speechStarts} 次 · 自动打断 ${interruptions} 次 · 未触发打断 ${ignoredSegments} 段${lastTimingText?'\n最近一轮：'+lastTimingText:''}`;}
  const supported=!!navigator.mediaDevices?.getUserMedia&&!!globalThis.AudioWorkletNode&&!!globalThis.WebSocket;
  const status=text=>{$('call-status').textContent=text;};
  function render(){start.disabled=active||busy||disabled||previewing||!voiceReady()||!supported;end.hidden=mute.hidden=interrupt.hidden=finish.hidden=!active;mute.textContent=muted?'恢复麦克风':'静音';mute.setAttribute('aria-pressed',String(muted));finish.disabled=muted||!['listening','speaking'].includes(phase);interrupt.disabled=!['speaking','replying','transcribing'].includes(phase);style.disabled=active||previewing;preview.disabled=active||busy||disabled||!voiceReady()||previewing;$('call-panel').dataset.active=String(active);$('call-panel').dataset.phase=phase;}
  function setPhase(value,text){phase=value;if(text)status(text);onExpression?.(value==='speaking'?'gentle':value==='listening'?'listening':'thinking');render();}
  function refreshVoices(){ $('call-voice').textContent=ttsState.ready?`ChatTTS 男声音色 · ${ttsState.device==='cuda'?'GPU':'CPU'} 本地合成`:(ttsState.error||'ChatTTS 模型正在准备');render();}
  async function refreshTTS(){try{const response=await fetch('/api/tts/status');ttsState=await response.json();}catch{ttsState={ready:false,error:'ChatTTS 本地语音状态暂不可用'};}refreshVoices();if(!destroyed&&!ttsState.ready)ttsTimer=setTimeout(refreshTTS,5000);}
  style.value=Object.hasOwn(voiceStyles,localStorage.getItem('companion-call-style'))?localStorage.getItem('companion-call-style'):'soft';
  function newSpeaker(){const callbacks={onSpeaking:()=>{if(replyMetrics&&replyMetrics.firstAudio===null)replyMetrics.firstAudio=performance.now()-replyMetrics.started;playback(true);if(active)setPhase('speaking',interruption?.value==='manual'?'小伴在说 · 点“打断，我来说”插话':'小伴在说 · 你可以直接开口，也可点按钮打断');},onSentenceStart:(text,hint)=>{if(active||previewing)onExpression?.(speechExpression(text,hint));},onHeard:text=>{heard+=text;}};return new ChatTTSSpeaker({context,style:style.value,onPlayback:playback,...callbacks});}
  function cancelReply(){generation++;interrupted ||= !!speaker||busy;replyMetrics=null;speaker?.cancel();speaker=null;playback(false);onStop?.();}
  function hangup(message='通话已结束，麦克风、连接和播报已停止。'){
    session++;active=false;cancelReply();socket?.close();socket=null;clearInterval(timer);timer=null;
    worklet?.disconnect();input?.disconnect();gain?.disconnect();worklet=input=gain=null;stream?.getTracks().forEach(t=>t.stop());stream=null;context?.close().catch(()=>{});context=null;
    muted=false;phase='idle';onActive?.(false);onExpression?.('idle');status(message);render();
    if($('call-input-meter'))$('call-input-meter').value=0;
  }
  async function respond(text,callSession,acousticEmotion){
    if(!active||callSession!==session||muted)return;
    const turn=++generation;const deadline=Date.now()+25000;
    while(busy){if(!active||turn!==generation||callSession!==session)return;if(Date.now()>deadline){hangup('上一轮尚未结束，请重新接通。');return;}await new Promise(r=>setTimeout(r,50));}
    if(!active||turn!==generation)return;
    const playbackContext=interrupted?{interrupted:true,heard:heard.slice(-1000)}:null;heard='';interrupted=false;
    $('call-caption').textContent='你：'+text;setPhase('replying','我听到了，正在回应…');onExpression?.(speechExpression(text,'listening'));
    replyMetrics={started:performance.now(),firstToken:null,firstAudio:null,asrMs:lastAsrMs};speaker=newSpeaker();const current=speaker;
    try{
      const metrics=replyMetrics;const answer=await onTurn(text,{acousticEmotion:document.getElementById('use-voice-emotion')?.checked?acousticEmotion:null,onDelta:delta=>{if(active&&turn===generation&&callSession===session){if(metrics.firstToken===null)metrics.firstToken=performance.now()-metrics.started;current.push(delta);}},onExpression:value=>{if(active&&turn===generation&&callSession===session)current.setExpressionHint(value);},playback:playbackContext});
      if(!active||turn!==generation||callSession!==session)return;
      if(!answer?.ok){current.cancel();replyMetrics=null;playback(false);speaker=null;setPhase('listening','这轮没有完成，我继续听；也可以用文字交流。');return;}
      $('call-caption').textContent='小伴：'+answer.text;
      await current.finish();playback(false);if(!active||turn!==generation)return;speaker=null;
      const ms=value=>value===null?'—':`${Math.round(value)} ms`;lastTimingText=`识别 ${ms(metrics.asrMs)} · 模型首字 ${ms(metrics.firstToken)} · 开始播报 ${ms(metrics.firstAudio)}`;replyMetrics=null;diagnostic();setPhase(muted?'muted':'listening',muted?'麦克风已静音':'我在听 · 随时可以继续说');
    }catch(e){if(active&&turn===generation)hangup(e.message);}
  }
  function event(data,callSession){
    if(!active||callSession!==session)return;
    if(data.type==='input-status'){receivedFrames=data.frames;diagnostic();}
    else if(data.type==='speech-ignored'){ignoredSegments++;diagnostic();}
    else if(data.type==='speech-start'&&!muted){speechStarts++;if(speaker||busy)interruptions++;diagnostic();cancelReply();setPhase('listening','嗯，你说，我在听。');}
    else if(data.type==='transcribing'&&!muted){transcribingAt=performance.now();setPhase('transcribing','正在本机识别 · 仍可继续开口');}
    else if(data.type==='transcript'&&!muted){lastAsrMs=transcribingAt?performance.now()-transcribingAt:null;if(data.text?.trim())void respond(data.text.trim().slice(0,4000),callSession,data.emotion);else setPhase('listening','没听清这句，我继续听。');}
    else if(data.type==='error')hangup(data.error);
  }
  async function connect(){
    if(active||disabled||busy||previewing||!voiceReady()||!supported)return;
    active=true;muted=false;const callSession=++session;beforeStart?.();onActive?.(true);setPhase('permission','请允许麦克风，通话会持续收音。');
    sentFrames=receivedFrames=speechStarts=interruptions=ignoredSegments=0;diagnostic();
    try{
      const r=await fetch('/api/call/status');const state=await r.json();if(!active||callSession!==session)return;if(interruption&&!localStorage.getItem('companion-call-interruption'))interruption.value=state.interruptionProfile||'speaker';if(!state.installed||!state.voice)throw Error('Pipecat 或本地语音模型尚未就绪，请稍后再试。');
      context=new AudioContext();await context.resume();const captured=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1}});
      if(!active||callSession!==session){captured.getTracks().forEach(t=>t.stop());return;}stream=captured;
      await context.audioWorklet.addModule('/call-pcm-worklet.js');if(!active||callSession!==session)return;
      const ws=new WebSocket(location.origin.replace(/^http/,'ws')+'/api/call/live');socket=ws;
      await new Promise((resolve,reject)=>{
        const timeout=setTimeout(()=>reject(Error('实时语音连接超时')),30000);
        ws.onmessage=message=>{let data;try{data=JSON.parse(message.data);}catch{return;}if(data.type==='ready'){clearTimeout(timeout);resolve();}else if(data.type==='error'){clearTimeout(timeout);reject(Error(data.error));}};
        ws.onerror=()=>{clearTimeout(timeout);reject(Error('实时语音连接失败'));};ws.onclose=()=>{clearTimeout(timeout);reject(Error('实时语音连接已关闭'));};
      });
      if(!active||callSession!==session){ws.close();return;}
      ws.onmessage=message=>{try{event(JSON.parse(message.data),callSession);}catch{}};ws.onclose=()=>{if(active&&callSession===session)hangup('实时语音连接已断开');};ws.onerror=()=>{if(active)hangup('实时语音网络异常');};
      if(interruption)ws.send(JSON.stringify({type:'interruption-profile',profile:interruption.value}));
      input=context.createMediaStreamSource(stream);worklet=new AudioWorkletNode(context,'call-pcm');gain=context.createGain();gain.gain.value=0;
      worklet.port.onmessage=message=>{if(!active||callSession!==session||ws.readyState!==1)return;if(ws.bufferedAmount>128000){hangup('音频连接拥塞，请重新接通');return;}sentFrames++;if(performance.now()-lastMeter>200){lastMeter=performance.now();const pcm=new Int16Array(message.data);const rms=Math.sqrt(pcm.reduce((sum,x)=>sum+(x/32768)**2,0)/pcm.length);if($('call-input-meter'))$('call-input-meter').value=Math.min(1,rms*8);diagnostic();}ws.send(message.data);};
      input.connect(worklet);worklet.connect(gain);gain.connect(context.destination);
      stream.getTracks().forEach(track=>track.onended=()=>{if(active)hangup('麦克风已断开');});
      const started=Date.now();timer=setInterval(()=>{const seconds=Math.floor((Date.now()-started)/1000);$('call-time').textContent=`${String(Math.floor(seconds/60)).padStart(2,'0')}:${String(seconds%60).padStart(2,'0')}`;},1000);
      speaker=newSpeaker();const greeting=speaker;speaker.push('喂，我在呢。你说，我听着。');const version=generation;await greeting.finish();playback(false);if(active&&version===generation){speaker=null;setPhase('listening','我在听 · 说完稍停一下');}
    }catch(e){if(active&&callSession===session)hangup(['NotAllowedError','NotFoundError','NotReadableError','SecurityError'].includes(e.name)?micError(e):e.message);}
  }
  start.onclick=connect;end.onclick=()=>hangup();
  mute.onclick=()=>{muted=!muted;stream?.getAudioTracks().forEach(t=>t.enabled=!muted);socket?.readyState===1&&socket.send(JSON.stringify({type:'mute',muted}));if(['speaking','replying'].includes(phase)){status(muted?'麦克风已静音，小伴继续说。':'你可以直接开口打断');render();}else setPhase(muted?'muted':'listening',muted?'麦克风已静音':'我在听');};
  interrupt.onclick=()=>{if(active){cancelReply();if(socket?.readyState===1)socket.send('{"type":"force-listen"}');setPhase(muted?'muted':'listening',muted?'请先恢复麦克风':'我停下了，你继续说。');}};
  finish.onclick=()=>{if(socket?.readyState===1)socket.send('{"type":"finish"}');};
  style.onchange=()=>localStorage.setItem('companion-call-style',style.value);
  preview.onclick=async()=>{previewing=true;render();let demo;try{context=new AudioContext();await context.resume();demo=newSpeaker();speaker=demo;status('正在试听 '+voiceStyles[style.value].label+' 风格');demo.push('你好呀，和你聊天很开心。慢慢说，我在听。');await demo.finish();status('试听结束，接通后可以开口打断。');}catch(e){status(e.message);}finally{if(speaker===demo)speaker=null;previewing=false;onExpression?.('idle');if(context){await context.close().catch(()=>{});context=null;}render();}};
  document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>{if(b.dataset.view!=='chat'&&active)hangup('已离开聊天页，通话结束。');}));
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&active)hangup('页面进入后台，通话结束。');});
  const destroy=()=>{hangup();destroyed=true;clearTimeout(refreshTimer);clearTimeout(ttsTimer);synth?.removeEventListener('voiceschanged',refreshVoices);};window.addEventListener('pagehide',destroy,{once:true});
  synth?.addEventListener('voiceschanged',refreshVoices);refreshVoices();const refreshTimer=setTimeout(()=>{if(!destroyed)refreshVoices();},1500);
  void refreshTTS();
  status(supported?'Pipecat 实时通话 · 直接开口即可打断 · 建议佩戴耳机':'此浏览器暂不支持实时音频通话');
  return{active:()=>active,hangup,destroy,setBusy(value){busy=value;render();},setDisabled(value){disabled=value;render();}};
}



