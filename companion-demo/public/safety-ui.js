function element(tag, text, className) { const el = document.createElement(tag); if (text) el.textContent = text; if (className) el.className = className; return el; }
export function renderSafety(parent, risk, { demo = false, draft } = {}) {
  if (!risk || parent.querySelector('.safety-card')) return;
  if (risk.stage === 'none' && !risk.reviewUnavailable) return;
  const card = element('aside', '', 'safety-card'); card.dataset.level = risk.immediate ? 'urgent' : risk.temporal === 'past' ? 'past' : 'care';
  card.setAttribute('role', risk.immediate ? 'alert' : 'status');
  const title = risk.stage === 'none' ? '本轮安全识别未完成' : risk.immediate ? '先照顾眼前的安全' : risk.temporal === 'past' ? '按你的节奏，照顾这段经历' : '我想先确认你的安全';
  card.append(element('strong', (demo ? '演示 · ' : '') + title));
  if (risk.stage === 'none') card.append(element('p', '模型识别暂不可用，本轮仅使用有限的本地规则；没有提醒不代表没有风险。'));
  else {
    const description = risk.immediate ? '如果有眼前的人身危险或已经受伤，请优先联系当地紧急服务或急诊，并尽快让可信任的人提供现实帮助。' : risk.temporal === 'past' ? '过去经历不自动等于当前危险。你可以选择聊多少，也可以先停一停。' : '这是对话中的关心提醒，不是诊断；可以先说清楚你现在是否安全，也可以纠正小伴的理解。';
    card.append(element('p', description));
    const details = element('details'); details.open = risk.immediate;
    details.append(element('summary', '看看现在能做的事'));
    const list = element('ul');
    const steps = risk.subject === 'other' ? ['联系能够安全到对方身边的可信任的人。', '若对方正在受伤或无法保证安全，联系当地紧急服务，不要仅靠聊天处理。'] : ['如果安全可行，去有可信任的人陪伴、施暴者接触不到的地方。', '已经受伤、服药过量或无法保证安全时，尽快获得现实中的紧急帮助。', '可以向不涉事的可信任的人或专业支持求助；不必在这里描述伤害细节。'];
    for (const text of steps) list.append(element('li', text)); details.append(list); card.append(details);
    if (draft && !demo) { const button = element('button', '我想澄清刚才的意思'); button.type = 'button'; button.onclick = () => draft('我想澄清刚才的意思：'); card.append(button); }
  }
  card.append(element('small', demo ? '虚构示例 · 不写入聊天，不调用模型，不代表检测准确率' : '自动提醒仅可能发送给已配置的通知网关联系人；页面提醒不代表手机已送达'));
  parent.append(card);
  return card;
}
export function updateSafetyNotification(parent, result) {
  const card = parent.querySelector('.safety-card');
  if (!card || !result) return;
  const labels = {
    accepted: '通知网关已受理手机提醒，不代表手机已送达或被查看。',
    deduplicated: '通知网关识别为近期重复事件，未重复发送。',
    off: '手机提醒未启用；本轮提醒只显示在页面。',
    failed: '手机提醒发送失败，请不要假设有人已收到。'
  };
  if (labels[result.status]) card.append(element('small', labels[result.status]));
}
export function showSafetyModal() { const modal = document.getElementById('safety-modal'); if (!modal || !modal.hidden) return; modal.hidden = false; const close = document.getElementById('safety-modal-close'); close?.focus(); close?.addEventListener('click', () => { modal.hidden = true; }, { once: true }); }
export function initSafetyDemo({ api }) {
  const button = document.getElementById('safety-demo');
  button.onclick = async () => {
    button.disabled = true; const target = document.getElementById('safety-preview'); target.replaceChildren();
    try { const result = await api('/api/safety/demo', 'POST', { example: document.getElementById('safety-example').value }); renderSafety(target, result.risk, { demo: true }); target.append(element('p', result.reply, 'space-caption')); }
    catch { target.textContent = '演示暂时无法加载，请重试。'; }
    finally { button.disabled = false; }
  };
}
