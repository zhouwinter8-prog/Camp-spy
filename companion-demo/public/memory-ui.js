export function initMemoryLibrary({ api }) {
  const $ = id => document.getElementById(id);
  async function refresh() {
    try {
      const status = await api('/api/memory-agent');
      $('memory-agent-enabled').checked = status.enabled;
      $('memory-agent-status').textContent = `已归档 ${status.archive} 句话 · ${status.atoms} 条原子陈述 · ${status.awaitingConfirmation || 0} 条待你确认 · ${status.running ? '正在整理' : '等待新记忆'}。` + status.jobs.filter(j => ['pending', 'failed'].includes(j.job)).map(j => `${j.job === 'pending' ? '待整理' : '整理失败'} ${j.count} 条`).join('，');
      $('memory-agent-method').textContent = status.method + (status.vector ? ` · ${status.vector.database} · ${status.vector.dimensions} 维 · ${status.vector.indexed} 个片段 · ${status.vector.ready ? (status.vector.syncing ? '正在同步' : '本机运行') : (status.vector.loading ? '正在加载模型' : status.vector.error || '尚未安装')} ` : '');
    } catch(e) { $('memory-agent-status').textContent = e.message; }
  }
  async function search() {
    const list = $('memory-agent-results');
    try {
      const rows = await api('/api/memory-agent/search', 'POST', { query: $('memory-agent-query').value });
      list.replaceChildren();
      if (!rows.length) list.textContent = '还没有匹配的记录。';
      for (const row of rows) {
        const card = document.createElement('article'); card.className = 'memory-source';
        const title = document.createElement('small'); title.textContent = `${row.role === 'user' ? '你说过' : '小伴说过'} · ${row.time_known ? new Date(row.created_at).toLocaleString('zh-CN') : '旧记录，原时间未知'}`;
        const method = document.createElement('small'); method.className='memory-match'; method.textContent = `${row.retrieval || '关键词'} · 综合权重 ${Number(row.score || 0).toFixed(2)}`;
        const quote = document.createElement('p'); quote.textContent = row.content; card.append(title, method, quote);
        for (const atom of row.atoms) {
          const fact = document.createElement('div'); fact.className = 'memory-atom';
          const kinds = { profile: '个人资料', preference: '偏好', relationship:'人物关系', event: '事件', emotion: '临时情绪', goal: '目标', correction: '更正', hypothesis: '假设' };
          const text = document.createElement('p'); text.textContent = `${atom.evidence} ｜ ${kinds[atom.kind] || atom.kind} · ${atom.tags.join(' / ')}`;
          const state = document.createElement('select'); state.setAttribute('aria-label', '原子陈述状态');
          for (const [value, label] of [['candidate', '候选'], ['confirmed', '已确认'], ['rejected', '提取不准确'], ['superseded', '已过时']]) { const option = document.createElement('option'); option.value = value; option.textContent = label; state.append(option); }
          state.value = atom.state;
          state.onchange = async () => { try { await api('/api/memory-agent/review', 'POST', { id: atom.id, state: state.value }); } catch(e) { $('memory-agent-status').textContent = e.message; } };
          fact.append(text, state); card.append(fact);
        }
        list.append(card);
      }
      await refresh();
    } catch(e) { list.textContent = e.message; }
  }
  $('memory-agent-search').onclick = search;
  const eventsButton=$('memory-agent-events');
  if(eventsButton)eventsButton.onclick=async()=>{
    const list=$('memory-agent-results');eventsButton.disabled=true;
    try{const events=await api('/api/memory-agent/events');list.replaceChildren();
      if(!events.length){list.textContent='还没有事件记忆。可以聊聊你正在准备的汇报、面试或考试。';return;}
      const labels={planned:'准备中',active:'进行中',completed:'已结束',cancelled:'已取消'};
      for(const event of events){const card=document.createElement('article');card.className='memory-source';const title=document.createElement('strong');title.textContent=event.title+' · '+(labels[event.stage]||event.stage);card.append(title);
        const policy=document.createElement('select');policy.setAttribute('aria-label','事件提及权限');for(const [value,label]of [['natural','可以自然提起'],['on_mention','仅我主动聊起'],['never','不再引用']]){const option=document.createElement('option');option.value=value;option.textContent=label;policy.append(option);}policy.value=event.policy;
        const status=document.createElement('p');status.setAttribute('role','status');policy.onchange=async()=>{policy.disabled=true;try{await api('/api/memory-agent/event-policy','POST',{id:event.id,policy:policy.value});event.policy=policy.value;status.textContent='已更新，原话仍保留。';}catch(e){policy.value=event.policy;status.textContent=e.message;}finally{policy.disabled=false;}};card.append(policy,status);
        for(const update of event.updates){const quote=document.createElement('p');quote.textContent=(labels[update.stage]||update.stage)+'：'+update.quote;const date=document.createElement('small');date.textContent=update.recordedAt?'记录于 '+new Date(update.recordedAt).toLocaleString('zh-CN'):'记录时间未知';card.append(quote,date);}list.append(card);
      }
    }catch(e){list.textContent=e.message;}finally{eventsButton.disabled=false;}
  };
  const relationButton=$('memory-agent-relations');
  if(relationButton)relationButton.onclick=async()=>{
    const list=$('memory-agent-results'),query=$('memory-agent-query').value.trim();
    if(!query){list.textContent='先输入人物或项目名称，例如小林、星河项目。';return;}
    relationButton.disabled=true;
    try{
      const graph=await api('/api/memory-agent/relationships','POST',{query});list.replaceChildren();
      if(!graph.edges.length){list.textContent='还没有已确认的相关关系。你可以在聊天里告诉小伴，确认后再来查看。';return;}
      if(graph.needsClarification){const note=document.createElement('p');note.textContent='存在同名或身份歧义，暂时保留不同线索，需要你确认。';list.append(note);}
      const nodes=new Map(graph.nodes.map(n=>[n.id,n]));
      for(const edge of graph.edges){
        const card=document.createElement('article');card.className='memory-source';
        const title=document.createElement('strong');title.textContent=`${nodes.get(edge.subject)?.name||''} → ${edge.predicate} → ${nodes.get(edge.object)?.name||''}${edge.negated?'（否定说法）':''}${edge.historical?'（历史说法）':''}`;
        const quote=document.createElement('p');quote.textContent=edge.evidence;
        const source=graph.sources.find(s=>s.id===edge.source),date=document.createElement('small');date.textContent=source?.recordedAt?'记录于 '+new Date(source.recordedAt).toLocaleString('zh-CN'):'原记录时间未知';
        card.append(title,quote,date);
        if(edge.newerSources.length){const note=document.createElement('small');note.textContent='有较新的不同说法，旧原话仅作为历史参考。';card.append(note);}
        list.append(card);
      }
    }catch(e){list.textContent=e.message;}finally{relationButton.disabled=false;}
  };
  $('memory-agent-query').onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); void search(); } };
  $('memory-agent-enabled').onchange = async () => { try { await api('/api/memory-agent', 'PUT', { enabled: $('memory-agent-enabled').checked }); } finally { await refresh(); } };
  $('memory-agent-retry').onclick = async () => { await api('/api/memory-agent/retry', 'POST', {}); await refresh(); };
  document.querySelector('[data-view="settings"]').addEventListener('click', () => void refresh());
  void refresh();
}
