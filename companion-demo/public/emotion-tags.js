export const emotionNames={HAPPY:'开心',SAD:'低落',ANGRY:'生气',NEUTRAL:'平静',FEARFUL:'害怕',DISGUSTED:'反感',SURPRISED:'惊讶'};
const eventNames={Laughter:'笑声',Crying:'哭声',Cough:'咳嗽',Sneeze:'喷嚏',Applause:'掌声',BGM:'背景音乐'};
export function normalizeEmotion(value){
 if(!value||value.source!=='sensevoice-small')return null;
 const labels=[...new Set((Array.isArray(value.labels)?value.labels:[]).filter(x=>Object.hasOwn(emotionNames,x)))].slice(0,3);
 const events=[...new Set((Array.isArray(value.events)?value.events:[]).filter(x=>Object.hasOwn(eventNames,x)))].slice(0,3);
 return labels.length||events.length?{source:'sensevoice-small',labels,events,uncertain:true}:null;
}
export function emotionCaption(value){const e=normalizeEmotion(value);return e?'语音线索（可能）：'+[...e.labels.map(x=>emotionNames[x]),...e.events.map(x=>eventNames[x])].join('、'):'';}
