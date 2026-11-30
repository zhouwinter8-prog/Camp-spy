class CallPCMProcessor extends AudioWorkletProcessor {
  constructor(){super();this.phase=0;this.sum=0;this.count=0;this.frame=new Int16Array(512);this.index=0;}
  process(inputs){
    const input=inputs[0]?.[0];if(!input)return true;
    for(const value of input){
      this.sum+=value;this.count++;this.phase+=16000;
      if(this.phase>=sampleRate){
        const sample=Math.max(-1,Math.min(1,this.sum/this.count));this.phase-=sampleRate;this.sum=0;this.count=0;
        this.frame[this.index++]=sample<0?sample*32768:sample*32767;
        if(this.index===512){this.port.postMessage(this.frame.buffer,[this.frame.buffer]);this.frame=new Int16Array(512);this.index=0;}
      }
    }
    return true;
  }
}
registerProcessor('call-pcm',CallPCMProcessor);
