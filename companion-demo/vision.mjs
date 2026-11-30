export function validateImages(value,enabled){
  if(value===undefined||(Array.isArray(value)&&value.length===0))return[];
  if(!enabled)throw Error('当前模型尚未启用图片理解');
  if(!Array.isArray(value)||value.length>3)throw Error('每次最多3张图片或视频关键帧');
  return value.map(uri=>{
    if(typeof uri!=='string'||uri.length>1500000)throw Error('单张图片过大，请重新选择');
    const match=uri.match(/^data:image\/(png|jpeg);base64,([A-Za-z0-9+/]+={0,2})$/);if(!match)throw Error('只接受本次上传的 PNG 或 JPEG 图像');
    const bytes=Buffer.from(match[2],'base64');
    if(bytes.length<24||bytes.length>1000000||bytes.toString('base64')!==match[2])throw Error('无效图片数据');
    const valid=match[1]==='png'?bytes.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])):bytes[0]===255&&bytes[1]===216&&bytes[2]===255;
    if(!valid)throw Error('图片内容与格式不一致');return uri;
  });
}
