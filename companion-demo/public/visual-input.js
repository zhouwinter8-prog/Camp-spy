export function initVisualInput({notify}){
  const $=id=>document.getElementById(id);let images=[],disabled=false;
  function render(){const list=$('visual-preview');list.replaceChildren();images.forEach((item,index)=>{const card=document.createElement('div');card.className='visual-thumb';const image=document.createElement('img');image.src=item.uri;image.alt=item.label;const remove=document.createElement('button');remove.type='button';remove.textContent='移除';remove.disabled=disabled;remove.onclick=()=>{images.splice(index,1);render();};card.append(image,remove);list.append(card);});$('visual-note').hidden=!images.length;}
  function frame(source,label){const canvas=document.createElement('canvas'),w=source.videoWidth||source.width,h=source.videoHeight||source.height,ratio=Math.min(1,1024/Math.max(w,h));canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);const drawing=canvas.getContext('2d');drawing.fillStyle='#fff';drawing.fillRect(0,0,canvas.width,canvas.height);drawing.drawImage(source,0,0,canvas.width,canvas.height);return{uri:canvas.toDataURL('image/jpeg',.78),label};}
  $('visual-add').onclick=()=>$('visual-file').click();
  $('visual-file').onchange=async()=>{
    const files=Array.from($('visual-file').files||[]);if(!files.length)return;
    try{
      if(files.length>3)throw Error('一次最多选择3张图片，或1个短视频');
      const selected=[];
      for(const file of files){
        if(file.size>40*1024*1024)throw Error('文件不能超过40MB');
        const url=URL.createObjectURL(file);
        try{
          if(file.type.startsWith('video/')){
            if(files.length!==1)throw Error('视频请单独选择');
            const video=document.createElement('video');video.preload='auto';video.muted=true;video.src=url;
            await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('视频读取超时，请换一个文件')),10000);video.onloadeddata=()=>{clearTimeout(timer);resolve();};video.onerror=()=>{clearTimeout(timer);reject(Error('视频格式无法读取'));};});
            if(!Number.isFinite(video.duration)||video.duration<.1||video.duration>60)throw Error('首版支持60秒以内的视频；仅发送3张关键帧，不发送声音和完整视频');
            for(const position of [.15,.5,.85]){await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('视频关键帧读取超时')),10000);video.onseeked=()=>{clearTimeout(timer);resolve();};video.onerror=()=>{clearTimeout(timer);reject(Error('视频关键帧读取失败'));};video.currentTime=Math.max(.01,video.duration*position);});selected.push(frame(video,'视频关键帧 '+video.currentTime.toFixed(1)+' 秒'));}
            video.removeAttribute('src');video.load();
          }else if(file.type.startsWith('image/')){const bitmap=await createImageBitmap(file);selected.push(frame(bitmap,'本次选择的图片'));bitmap.close();}
          else throw Error('请选择图片或短视频');
        }finally{URL.revokeObjectURL(url);}
      }
      images=selected;render();notify('图片已准备好，点击发送后才交给模型。');
    }catch(e){notify(e.message,true);}finally{$('visual-file').value='';}
  };
  return{images:()=>images.map(item=>item.uri),clear(){images=[];render();},setDisabled(value){disabled=value;$('visual-add').disabled=value;render();}};
}
