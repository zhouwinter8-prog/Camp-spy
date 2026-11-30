export function initVersionWatch({api,initial,isBusy}) {
  const panel=document.getElementById('client-update'),button=document.getElementById('client-reload');
  async function check(){
    if(document.hidden)return;
    try{const status=await api('/api/status');if(status.uiVersion&&status.uiVersion!==initial){panel.hidden=false;button.disabled=isBusy();button.textContent=isBusy()?'通话或回复结束后可更新':'更新页面（保留聊天草稿）';}}catch{}
  }
  button.onclick=()=>{
    if(isBusy())return;
    const draft={message:document.getElementById('message').value,memory:document.getElementById('memory').value,activity:document.getElementById('activity').value};
    sessionStorage.setItem('companion-update-draft',JSON.stringify(draft));location.reload();
  };
  const timer=setInterval(()=>void check(),15000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)void check();});
  window.addEventListener('pagehide',()=>clearInterval(timer),{once:true});
}
