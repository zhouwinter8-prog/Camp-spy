import {normalizeSpeechExpression,speechDelivery} from './speech-expression.js';
import {speechChunks} from './voice-call.js';

// A short reservoir absorbs synthesis jitter; cancellation still stops every scheduled source.
export class ChatTTSSpeaker{
  constructor({context,style,onSpeaking,onHeard,onPlayback,onBuffering,onSentenceStart,bufferSeconds=.85,endpoint='/api/tts',engineName='ChatTTS',fetcher=(...args)=>globalThis.fetch(...args)}){
    Object.assign(this,{context,style,onSpeaking,onHeard,onPlayback,onBuffering,onSentenceStart,bufferSeconds,endpoint,engineName,fetcher});
    this.buffer='';this.queue=[];this.sources=new Set();this.pending=[];this.pendingSeconds=0;this.cursor=0;this.waiters=[];this.cancelled=false;this.producing=false;this.started=false;this.buffering=true;this.underruns=0;this.expressionHint='gentle';this.expressionTimers=new Set();
  }
  push(delta){if(this.cancelled||this.error)return;this.buffer+=delta;let match;while((match=this.buffer.match(/^([\s\S]{12,60}?[。！？!?\n]|[\s\S]{60})/))){this.enqueue(match[1]);this.buffer=this.buffer.slice(match[1].length);}}
  enqueue(text){for(const sentence of speechChunks(text.replace(/[\[\]]/g,'')))if(sentence.trim())this.queue.push({text:sentence,delivery:speechDelivery(sentence,this.expressionHint)});void this.pump();}
  settle(){if(!this.producing&&!this.queue.length&&!this.sources.size&&!this.pending.length){for(const resolve of this.waiters.splice(0))resolve();}}
  report(tracker){if(tracker.closed&&tracker.remaining===0&&tracker.received&&!tracker.reported&&!this.cancelled){tracker.reported=true;this.onHeard?.(tracker.text);}}
  flushAudio(force=false){
    if(this.cancelled||!this.pending.length)return;
    if(this.buffering&&!force&&this.pendingSeconds<this.bufferSeconds)return;
    this.cursor=Math.max(this.context.currentTime+.025,this.cursor);
    if(this.buffering)this.buffering=false;
    if(!this.started){this.started=true;this.onPlayback?.(true);}
    for(const {audio,tracker} of this.pending.splice(0)){
      const source=this.context.createBufferSource();source.buffer=audio;source.connect(this.context.destination);this.sources.add(source);
      source.onended=()=>{this.sources.delete(source);source.disconnect();tracker.remaining--;this.report(tracker);this.settle();};
      this.scheduleExpression(tracker,this.cursor);source.start(this.cursor);this.cursor+=audio.duration;
    }
    this.pendingSeconds=0;
  }
  setExpressionHint(value){this.expressionHint=normalizeSpeechExpression(value);}
  scheduleExpression(tracker,at){
    if(tracker.expressionScheduled)return;tracker.expressionScheduled=true;
    const schedule=()=>{const timer=setTimeout(()=>{this.expressionTimers.delete(timer);if(this.cancelled||this.error||tracker.remaining===0)return;const remaining=at-this.context.currentTime;if(remaining>.008){schedule();return;}this.onSpeaking?.();this.onSentenceStart?.(tracker.text,tracker.delivery.expression);},Math.max(0,(at-this.context.currentTime)*1000));this.expressionTimers.add(timer);};schedule();
  }
  clearExpressionTimers(){for(const timer of this.expressionTimers)clearTimeout(timer);this.expressionTimers.clear();}
  accept(event,tracker){
    if(this.cancelled)return;
    const binary=atob(event.pcm),audio=this.context.createBuffer(1,binary.length/2,event.sampleRate),values=audio.getChannelData(0);
    for(let i=0;i<values.length;i++){let n=binary.charCodeAt(i*2)|(binary.charCodeAt(i*2+1)<<8);if(n>=32768)n-=65536;values[i]=n/32768;}
    if(!this.buffering&&this.cursor<this.context.currentTime+.015){this.buffering=true;this.underruns++;this.onBuffering?.(this.underruns);}
    tracker.remaining++;tracker.received=true;this.pending.push({audio,tracker});this.pendingSeconds+=audio.duration;this.flushAudio();
  }
  async pump(){
    if(this.producing||this.cancelled||this.error)return;this.producing=true;
    try{while(this.queue.length&&!this.cancelled){
      const {text,delivery}=this.queue.shift(),tracker={text,delivery,closed:false,remaining:0,received:false,reported:false};this.abort=new AbortController();
      const response=await this.fetcher(this.endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,style:this.style,expression:delivery.expression}),signal:this.abort.signal});
      if(!response.ok){const body=await response.json();throw Error(body.error||`${this.engineName} 暂不可用`);}
      const reader=response.body.getReader(),decoder=new TextDecoder();let pending='',completed=false;
      while(!this.cancelled){const {value,done}=await reader.read();if(done)break;pending+=decoder.decode(value,{stream:true});let end;
        while((end=pending.indexOf('\n\n'))>=0){const block=pending.slice(0,end);pending=pending.slice(end+2);const line=block.split('\n').find(x=>x.startsWith('data:'));if(!line)continue;const event=JSON.parse(line.slice(5));
          if(event.type==='error')throw Error(event.error);
          if(event.type==='done'){completed=true;continue;}
          if(event.type==='audio')this.accept(event,tracker);
        }
      }
      if(this.cancelled)break;if(!completed)throw Error(`${this.engineName} 音频连接中断`);
      tracker.closed=true;this.flushAudio(true);this.report(tracker);
    }}catch(error){if(!this.cancelled){this.error=error.message;this.clearExpressionTimers();this.buffer='';this.queue=[];this.pending=[];this.pendingSeconds=0;for(const source of this.sources){source.onended=null;source.stop();source.disconnect();}this.sources.clear();this.onPlayback?.(false);}}
    finally{this.producing=false;this.settle();}
  }
  async finish(){if(this.cancelled)return;this.enqueue(this.buffer);this.buffer='';if(this.producing||this.queue.length||this.sources.size||this.pending.length)await new Promise(resolve=>this.waiters.push(resolve));this.onPlayback?.(false);if(this.error&&!this.cancelled)throw Error(this.error);}
  cancel(){if(this.cancelled)return;this.cancelled=true;this.clearExpressionTimers();this.abort?.abort();this.buffer='';this.queue=[];this.pending=[];this.pendingSeconds=0;for(const source of this.sources){source.onended=null;source.stop();source.disconnect();}this.sources.clear();this.onPlayback?.(false);for(const resolve of this.waiters.splice(0))resolve();}
}
