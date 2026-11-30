export function renderMemorySources(container, sources, { api, draft, notify }) {
  if (!sources?.length || container.querySelector('.memory-provenance')) return;
  const details = document.createElement('details'); details.className = 'memory-provenance';
  const summary = document.createElement('summary'); summary.textContent = '想起你说过的一件事'; details.append(summary);
  for (const source of sources) {
    const card = document.createElement('div'); card.className = 'remembered-source'; card.dataset.memorySource = source.id;
    const date = document.createElement('small'); date.textContent = source.recordedAt ? '你说过 · ' + new Date(source.recordedAt).toLocaleString('zh-CN') : '你说过 · 旧记录，原时间未知';
    const quote = document.createElement('blockquote'); quote.textContent = source.quote;
    const actions = document.createElement('div'); actions.className = 'remembered-actions';
    const status = document.createElement('p'); status.className = 'remembered-status'; status.setAttribute('role', 'status');
    if(source.event){
      const policy=document.createElement('select');policy.setAttribute('aria-label','这件事什么时候可以提起');
      for(const [value,label]of [['natural','可以自然提起'],['on_mention','仅我主动聊起'],['never','不再引用']]){const option=document.createElement('option');option.value=value;option.textContent=label;policy.append(option);}
      policy.value=source.event.policy;
      policy.onchange=async()=>{policy.disabled=true;try{await api('/api/memory-agent/event-policy','POST',{id:source.event.id,policy:policy.value});source.event.policy=policy.value;status.textContent=policy.value==='on_mention'?'好，等你主动聊这件事时再接着说。':policy.value==='never'?'好，这件事的旧记忆不再用于回复。':'已恢复自然提起。';}catch(e){status.textContent=e.message;policy.value=source.event.policy;}finally{policy.disabled=false;}};
      actions.append(policy);
      const defer=document.createElement('button');defer.type='button';defer.textContent='以后别主动提';defer.onclick=()=>{policy.value='on_mention';void policy.onchange();};actions.append(defer);
    }
    async function update(action) {
      actions.querySelectorAll('button').forEach(b => b.disabled = true);
      try {
        await api('/api/memory-agent/feedback', 'POST', { id: source.id, action });
        const text = action === 'forget' ? '这条原话已从记忆库删除，后续不再引用。原始聊天记录仍保留。' : action === 'changed' ? '旧说法已停用。你可以告诉小伴现在的变化。' : '这条记忆已停用。你可以告诉小伴正确的情况。';
        document.querySelectorAll('[data-memory-source]').forEach(node => { if (node.dataset.memorySource === source.id) { node.replaceChildren(); const p = document.createElement('p'); p.textContent = text; node.append(p); } });
        if (action !== 'forget') draft(action === 'changed' ? '关于刚才提到的那件事，现在的情况是：' : '关于刚才提到的那件事，我想更正：');
        notify?.(text);
      } catch(e) { status.textContent = e.message; actions.querySelectorAll('button').forEach(b => b.disabled = false); }
    }
    for (const [action, label] of [['changed', '现在变了'], ['wrong', '记错了'], ['forget', '忘掉这件事']]) {
      const button = document.createElement('button'); button.type = 'button'; button.textContent = label;
      button.onclick = () => {
        if (action !== 'forget') return void update(action);
        if (actions.querySelector('[data-confirm-forget]')) return;
        status.textContent = '删除记忆库中的这条原话和标签，停止后续引用；原始聊天记录仍保留。';
        const confirm = document.createElement('button'); confirm.type = 'button'; confirm.dataset.confirmForget = 'true'; confirm.textContent = '确认忘掉'; confirm.onclick = () => void update('forget');
        const cancel = document.createElement('button'); cancel.type = 'button'; cancel.textContent = '取消'; cancel.onclick = () => { confirm.remove(); cancel.remove(); status.textContent = ''; };
        actions.append(confirm, cancel);
      };
      actions.append(button);
    }
    card.append(date, quote, actions, status); details.append(card);
  }
  container.insertBefore(details, container.querySelector('.music-cards'));
  details.addEventListener('toggle', () => { if (details.open) details.scrollIntoView({ block: 'nearest' }); });
}
