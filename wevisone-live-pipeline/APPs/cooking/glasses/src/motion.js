'use strict';

// Retained widgets interpolate from immutable base geometry on one shared clock.
// The caller writes poses only while the last business destination is Accepted.
function createMotionGroup(_ui,{now=()=>Date.now()}={}) {
  const records=new Map(),completed=new Set();
  let scope=null,geometry=null,wanted=new Set(),version=0;
  function apply(target,record) {
    const {spec}=record,t=spec.iterations===1?Math.min(record.elapsed/spec.durationMs,1):(record.elapsed%spec.durationMs)/spec.durationMs;
    const pose={};
    for(const [property,keys] of Object.entries(spec.tracks)) {
      let i=0;while(i+1<keys.length && keys[i+1][0]<=t)i++;
      const [start,value]=keys[i],next=keys[i+1];
      let fraction=next?(t-start)/(next[0]-start):0;
      if(!spec.linear)fraction=fraction*fraction*(3-2*fraction);
      pose[property]=property==='SpriteFrame' || !next?value:value+(next[1]-value)*fraction;
    }
    const base=target.basePosition || [0,0];
    if('TranslationX' in pose || 'TranslationY' in pose) {
      const position=[base[0]+(pose.TranslationX || 0),base[1]+(pose.TranslationY || 0),0],key=position.join(',');
      if(record.position!==key){target.image.setPosition(position);record.position=key;}
    }
    if('Opacity' in pose && record.opacity!==pose.Opacity){target.image.getLocalStyle().setOpacity(pose.Opacity);record.opacity=pose.Opacity;}
    if('SpriteFrame' in pose && record.frame!==pose.SpriteFrame){target.image.setSpriteFrame(pose.SpriteFrame);record.frame=pose.SpriteFrame;}
  }
  function release(target) {
    const record=records.get(target);if(!record)return;
    if(record.spec.holdOnce && record.finished)completed.add(record.spec.holdOnce);
    if(record.position!==undefined)target.image.setPosition([...(target.basePosition || [0,0]),0]);
    records.delete(target);version++;
  }
  function attach(target,spec) {
    wanted.add(target);const signature=JSON.stringify(spec),previous=records.get(target);
    if(previous?.signature===signature)return;
    if(previous)release(target);
    const settled=Boolean(spec.holdOnce && completed.has(spec.holdOnce));
    const record={spec,signature,elapsed:settled?spec.durationMs:0,finished:settled,playing:false,lastAt:null,error:null};
    records.set(target,record);version++;
    try{apply(target,record);}catch(error){record.error='动效暂不可用：'+error.message;}
  }
  function control(running,imagesReady,time=now()) {
    for(const target of [...records.keys()])if(!wanted.has(target))release(target);
    for(const record of records.values()) {
      const playing=imagesReady && !record.finished && (record.spec.alwaysPlay || running);
      if(record.playing!==playing){record.playing=playing;record.lastAt=playing?time:null;}
    }
  }
  function tick(time=now()) {
    for(const [target,record] of records)if(record.playing && !record.error) {
      record.elapsed+=Math.max(0,time-record.lastAt);record.lastAt=time;
      if(record.spec.iterations===1 && record.elapsed>=record.spec.durationMs) {
        record.elapsed=record.spec.durationMs;record.finished=true;record.playing=false;
        if(record.spec.holdOnce)completed.add(record.spec.holdOnce);if(record.spec.awaitFinished)version++;
      }
      try{apply(target,record);}catch(error){record.error='动效暂不可用：'+error.message;version++;}
    }
  }
  return {attach,release,control,tick,hold(time=now()){for(const record of records.values())if(record.playing)record.lastAt=time;},
    status(){const values=[...records.values()];return{version,error:values.find(x=>x.error)?.error || null,ready:values.every(x=>!x.error && (!x.spec.awaitFinished || x.finished))};},
    begin(nextScope,nextGeometry=null){wanted=new Set();const key=JSON.stringify(nextGeometry);if(scope!==nextScope || geometry!==key){for(const target of [...records.keys()])release(target);if(scope!==nextScope)completed.clear();scope=nextScope;geometry=key;}},
    hide(){for(const target of [...records.keys()])release(target);wanted.clear();},
    pause(){for(const record of records.values()){record.playing=false;record.lastAt=null;}},
  };
}

function overlayMotion(name,scaleX,scaleY,metadata={}) {
  const scale=(keys,s)=>keys.map(([t,v])=>[t,v*s]);
  if(metadata.motion?.kind==='cut')return {durationMs:metadata.motion.cycleMs,tracks:{TranslationY:scale([[0,0],[200/1500,0],[500/1500,metadata.motion.downOffsetY],[600/1500,metadata.motion.downOffsetY],[850/1500,0],[1,0]],scaleY)}};
  if(name==='knife')return {durationMs:1000,tracks:{TranslationY:scale([[0,0],[.35,-9],[.6,0],[1,0]],scaleY)}};
  if(name==='spatula')return {durationMs:1200,tracks:{TranslationX:scale([[0,0],[.25,10],[.5,0],[.75,-10],[1,0]],scaleX),TranslationY:scale([[0,0],[.25,-4],[.5,0],[.75,4],[1,0]],scaleY)}};
  if(name.startsWith('pour'))return {durationMs:1100,tracks:{TranslationY:scale([[0,0],[.5,3],[1,0]],scaleY),Opacity:[[0,1],[.5,.85],[1,1]]}};
  if(name.startsWith('steam'))return {durationMs:1800,tracks:{TranslationY:scale([[0,0],[.5,-10],[1,0]],scaleY),Opacity:[[0,1],[.3,.6],[.7,.25],[1,1]]}};
  if(name==='plating')return {durationMs:1200,iterations:1,holdOnce:'plating',tracks:{TranslationX:scale([[0,0],[.5,10],[1,18]],scaleX),TranslationY:scale([[0,0],[.5,-3],[1,1]],scaleY)}};
  return null;
}

function spriteMotion(animation) {
  const holds=animation.frameDurationsMs || Array(animation.frameCount).fill(1000/animation.fps),durationMs=holds.reduce((sum,x)=>sum+x,0);
  let elapsed=0;const keys=holds.map((hold,frame)=>{const key=[elapsed/durationMs,frame];elapsed+=hold;return key;});keys.push([1,animation.frameCount-1]);
  return {durationMs,linear:true,grid:[animation.columns,animation.rows],tracks:{SpriteFrame:keys}};
}

module.exports={createMotionGroup,overlayMotion,spriteMotion};
