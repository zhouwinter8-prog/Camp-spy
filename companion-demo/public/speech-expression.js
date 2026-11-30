const expressions=new Set(['gentle','happy','listening','sleepy','curious','concerned']);
export const normalizeSpeechExpression=value=>expressions.has(value)?value:'gentle';

// Conservative delivery controls: keep the speaker identity, change only prosody.
export function speechDelivery(text,hint='gentle'){
  const expression=speechExpression(text,hint);
  const profiles={happy:{speed:6,rate:1.06,pitch:1.02},curious:{speed:5,rate:1,pitch:1.01},concerned:{speed:4,rate:.94,pitch:.98},sleepy:{speed:3,rate:.9,pitch:.98},gentle:{speed:4,rate:.96,pitch:1},listening:{speed:5,rate:1,pitch:1}};
  return {expression,...profiles[expression]};
}

// Expressions describe the companion's delivery, not a diagnosis of the listener.
// Local cues override the model's reply-level hint, without another API request.
export function speechExpression(text,hint='gentle'){
  const value=String(text||'').trim();
  if(/难过|悲伤|委屈|害怕|担心|失落|受伤|不好受|不开心|不高兴|难受|孤单|痛苦|生气|愤怒|烦躁|心疼|不容易|勉强.{0,3}(?:开心|笑)|抱抱|是否安全|现在安全吗|伤害自己/.test(value))return'concerned';
  if(/晚安|好好睡|睡个|休息|放松|做个好梦|睡觉|歇一会/.test(value))return'sleepy';
  const positive=value.replace(/不(?:太|怎么|那么|再)?(?:开心|高兴|快乐)|没(?:有)?(?:成功|完成|做到)|还没(?:完成|做到)|不用勉强笑/g,'');
  if(/太好了|真棒|好消息|恭喜|替你.{0,3}(?:高兴|开心)|值得.{0,3}庆祝|开心|高兴|快乐|惊喜|期待|兴奋|成功|做到了|完成了|哈哈|好耶/.test(positive))return'happy';
  if(/我在|陪着|陪你|慢慢来|慢慢说|慢慢聊|没关系|不着急|不用急|辛苦了|听你说|我们一起/.test(value))return'gentle';
  if(/好奇|想听听|能说说|愿意说说|想聊|要不要|你觉得|你想|[？?]/.test(value))return'curious';
  return normalizeSpeechExpression(hint);
}
