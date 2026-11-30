export function initRealtimeSettings({api}){
 const $=id=>document.getElementById(id);
 const fields=['turnDetection','interruptionProfile','confidence','startMs','stopMs','minVolume','maxTurnSeconds','prerollMs'];
 let dirty=false;
 function render(data){
  if(!dirty)for(const key of fields)$('realtime-'+key).value=String(data.settings[key]??(key==='interruptionProfile'?'speaker':''));
  const host=$('realtime-capabilities');host.replaceChildren();
  for(const item of data.capabilities){
   const row=document.createElement('article');row.className='memory-source';
   const title=document.createElement('strong');title.textContent=item.name+' · '+(item.state.startsWith('需')?'待配置（'+item.state+'）':item.state);
   const text=document.createElement('p');text.className='space-caption';text.textContent=item.detail;row.append(title,text);
   if(item.credentials){const keys=document.createElement('small');keys.textContent=Object.entries(item.credentials).map(([name,exists])=>name+'：'+(exists?'已设置（未验证服务）':'未设置')).join(' · ');row.append(keys);}
   host.append(row);
  }
  if(data.adapters?.length){const row=document.createElement('article');row.className='memory-source';const title=document.createElement('strong');title.textContent='已安装框架的服务适配器目录';const note=document.createElement('p');note.className='space-caption';note.textContent='以下仅代表官方适配器文件存在；可选依赖、账号和具体调用尚未逐项验证，不能视为已接入。';const list=document.createElement('p');list.className='space-caption';list.textContent=data.adapters.join(' · ');row.append(title,note,list);host.append(row);}
 }
 async function load(){try{render(await api('/api/realtime'));}catch(e){$('realtime-notice').textContent=e.message;}}
 $('realtime-form').addEventListener('input',()=>{dirty=true;});
 $('realtime-form').onsubmit=async event=>{event.preventDefault();const button=$('realtime-form').querySelector('button[type="submit"]');button.disabled=true;try{const input=Object.fromEntries(fields.map(key=>[key,['turnDetection','interruptionProfile'].includes(key)?$('realtime-'+key).value:Number($('realtime-'+key).value)]));await api('/api/realtime','PUT',input);dirty=false;$('realtime-notice').textContent='已保存，下次接通时使用这些参数。';}catch(e){$('realtime-notice').textContent=e.message;}finally{button.disabled=false;}};
 document.querySelector('[data-view="settings"]').addEventListener('click',()=>void load());void load();
}
