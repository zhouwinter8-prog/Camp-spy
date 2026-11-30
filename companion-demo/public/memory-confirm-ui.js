export function initMemoryConfirmations({ api, conversation }) {
  const host = document.getElementById('memory-confirmations'); let busy = false, displayed;
  async function refresh() {
    if (busy || document.hidden || document.getElementById('chat-view').hidden) return;
    busy = true;
    try {
      const items = await api('/api/memory-agent/proposals?conversation=' + encodeURIComponent(conversation));
      const item = items[0];
      if (!item) { host.replaceChildren(); host.hidden = true; displayed = null; return; }
      if (displayed === item.id) return;
      displayed = item.id; host.hidden = false; host.replaceChildren();
      const question = document.createElement('strong'); question.textContent = '我记下这件事可以吗？';
      const quote = document.createElement('p'); quote.textContent = item.evidence;
      const note = document.createElement('small'); note.textContent = '你同意后，才会作为长期记忆用于以后的聊天。';
      const controls = document.createElement('div'); controls.className = 'remembered-actions';
      const status = document.createElement('p'); status.setAttribute('role','status'); status.className='remembered-status';
      for (const [consent,label] of [[true,'可以，记下来'],[false,'这次不用记']]) {
        const button = document.createElement('button'); button.type='button'; button.textContent=label;
        button.onclick=async()=>{
          controls.querySelectorAll('button').forEach(b=>b.disabled=true);
          try {
            await api('/api/memory-agent/confirm','POST',{id:item.id,consent});
            status.textContent=consent?'好，这件小事记下了。':'好，这件事不加入长期记忆。';
            controls.remove(); displayed=null;
          } catch(e) {status.textContent=e.message;controls.querySelectorAll('button').forEach(b=>b.disabled=false);}
        };
        controls.append(button);
      }
      host.append(question,quote,note,controls,status);
    } catch { /* A transient refresh failure must not interrupt conversation. */ }
    finally {busy=false;}
  }
  void refresh(); const timer=setInterval(()=>void refresh(),3000);
  window.addEventListener('pagehide',()=>clearInterval(timer),{once:true});
  document.querySelector('[data-view="chat"]').addEventListener('click',()=>void refresh());
  return {refresh};
}
