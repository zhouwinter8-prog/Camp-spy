const $ = id => document.getElementById(id);
function element(tag, className, text) { const el = document.createElement(tag); if (className) el.className = className; if (text !== undefined) el.textContent = text; return el; }
export function initSpace({ api, onDiscuss }) {
  let state;
  const message = (s, error = false) => { $('space-notice').textContent = s; $('space-notice').classList.toggle('error', error); };
  const show = view => {
    $('chat-view').hidden = view !== 'chat'; $('space-view').hidden = view !== 'space';
    $('settings-view').hidden = view !== 'settings';
    document.querySelectorAll('[data-view]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.view === view)));
  };
  document.querySelectorAll('[data-view]').forEach(b => b.onclick = async () => { show(b.dataset.view); if (b.dataset.view === 'space') await load(); });
  async function update(path, method, value, confirmation) {
    try { state = await api(path, method, value); render(); message(confirmation); return true; } catch(e) { message(e.message, true); return false; }
  }
  function shareControl(item, type) {
    const label = element('label', 'share-check'); const check = element('input'); check.type = 'checkbox'; check.checked = item.share;
    label.append(check, document.createTextNode('用于对话'));
    check.onchange = async () => { check.disabled = true; await update('/api/soul/' + type + '/' + item.id, 'PATCH', { share: check.checked }, check.checked ? '已允许小伴参考这条记录。' : '已停止在之后的对话中提供这条记录。之前聊天中的相关内容需单独清空。'); };
    return label;
  }
  function removeButton(item, type) {
    const b = element('button', 'delete-entry', '删除'); b.type = 'button'; b.setAttribute('aria-label', '删除' + (type === 'diary' ? '日记' : '目标') + '：' + (item.note || item.title || item.date));
    b.onclick = async () => { b.disabled = true; await update('/api/soul/' + type + '/' + item.id, 'DELETE', {}, '记录已删除。之前聊天中的相关内容需单独清空。'); }; return b;
  }
  function render() {
    const selectedActivity = $('activity').value;
    $('activity').replaceChildren(); state.activities.forEach(item => { const option = element('option', '', item.name); option.value = item.id; $('activity').append(option); });
    if (state.activities.some(a => a.id === selectedActivity)) $('activity').value = selectedActivity;
    const diaryList = $('diary-list'); diaryList.replaceChildren();
    if (!state.diary.length) diaryList.append(element('p', 'space-empty', '你的第一条心情记录，会留在这里。'));
    state.diary.forEach(item => {
      const row = element('article', 'space-entry'); row.append(element('div', 'entry-title', `${item.date} · ${state.emotions[item.emotion]} · 强度 ${item.intensity}/5`));
      if (item.note) row.append(element('p', '', item.note));
      const actions = element('div', 'entry-actions'); actions.append(shareControl(item, 'diary'), removeButton(item, 'diary')); row.append(actions); diaryList.append(row);
    });
    $('week-days').replaceChildren();
    state.stats.days.forEach(day => {
      const cell = element('div', 'week-day'); cell.append(element('span', '', day.date.slice(5)), element('strong', '', day.count ? day.count + ' 条' : '—'));
      cell.setAttribute('aria-label', `${day.date}，${day.count} 条记录`); $('week-days').append(cell);
    });
    $('emotion-stats').replaceChildren();
    for (const item of state.stats.distribution.filter(e => e.count)) {
      const row = element('div', 'emotion-stat'); const bar = element('meter'); bar.min = 0; bar.max = Math.max(1, state.stats.total); bar.value = item.count; bar.setAttribute('aria-label', item.label + '的记录数');
      row.append(element('span', '', item.label), bar, element('span', '', item.count + ' 条')); $('emotion-stats').append(row);
    }
    $('stats-summary').textContent = state.stats.total ? `${state.stats.from} — ${state.stats.to}，共 ${state.stats.total} 条自评记录。分布表示记录次数，不代表情绪好坏。` : '这七天还没有心情记录。可以从今天开始，不必补齐每一天。';
    const goals = $('goal-list'); goals.replaceChildren();
    if (!state.goals.length) goals.append(element('p', 'space-empty', '暂时没有小目标，休息也可以。'));
    state.goals.forEach(item => {
      const row = element('article', 'space-entry'); const label = element('label', 'goal-toggle');
      const checkbox = element('input'); checkbox.type = 'checkbox'; checkbox.checked = item.completed;
      const title = element('span', item.completed ? 'completed' : '', item.title); label.append(checkbox, title);
      checkbox.onchange = async () => { checkbox.disabled = true; await update('/api/soul/goals/' + item.id, 'PATCH', { completed: checkbox.checked }, checkbox.checked ? '这一小步，完成了。' : '已重新放回待办。'); };
      const actions = element('div', 'entry-actions'); actions.append(shareControl(item, 'goals'), removeButton(item, 'goals')); row.append(label, actions); goals.append(row);
    });
    $('profile-name').value = state.profile.nickname; $('profile-style').value = state.profile.style; $('profile-share').checked = state.profile.share;
    document.querySelectorAll('[name="profile-values"]').forEach(c => c.checked = state.profile.values.includes(c.value));
  }
  async function load() { try { state = await api('/api/soul'); render(); } catch(e) { message(e.message, true); } }
  $('diary-intensity').oninput = () => { $('intensity-label').textContent = $('diary-intensity').value + ' / 5'; };
  $('diary-form').onsubmit = async e => {
    e.preventDefault(); const b = e.currentTarget.querySelector('[type=submit]'); b.disabled = true;
    const emotion = document.querySelector('[name="diary-emotion"]:checked')?.value;
    if (await update('/api/soul/diary', 'POST', { date: $('diary-date').value, emotion, intensity: Number($('diary-intensity').value), note: $('diary-note').value, share: $('diary-share').checked }, '这一刻，收好了。')) { $('diary-note').value = ''; $('diary-share').checked = false; }
    b.disabled = false;
  };
  $('goal-form').onsubmit = async e => {
    e.preventDefault(); const b = e.currentTarget.querySelector('[type=submit]'); b.disabled = true;
    if (await update('/api/soul/goals', 'POST', { title: $('goal-title').value, share: $('goal-share').checked }, '小目标已保存。')) { $('goal-title').value = ''; $('goal-share').checked = false; } b.disabled = false;
  };
  $('profile-form').onsubmit = async e => {
    e.preventDefault(); const b = e.currentTarget.querySelector('[type=submit]'); b.disabled = true;
    await update('/api/soul/profile', 'PUT', { nickname: $('profile-name').value, style: $('profile-style').value, values: [...document.querySelectorAll('[name="profile-values"]:checked')].map(c => c.value), share: $('profile-share').checked }, '相处偏好已保存。'); b.disabled = false;
  };
  $('explore-start').onclick = () => { show('chat'); onDiscuss('explore', '陪我探索一下最近更看重的事，先从一个轻松的具体情境开始吧。'); };
  async function init() {
    try {
      state = await api('/api/soul');
      for (const [id, name] of Object.entries(state.emotions)) {
        const label = element('label', 'mood-option'); const input = element('input'); input.type = 'radio'; input.name = 'diary-emotion'; input.value = id; input.required = true;
        label.append(input, element('span', '', name)); $('mood-options').append(label);
      }
      for (const value of ['自由', '友谊', '创造', '成长', '安稳', '家庭']) {
        const label = element('label', 'mood-option'); const input = element('input'); input.type = 'checkbox'; input.name = 'profile-values'; input.value = value;
        input.onchange = () => { if (document.querySelectorAll('[name="profile-values"]:checked').length > 3) { input.checked = false; message('最多选择三项，可以随时调整。', true); } };
        label.append(input, element('span', '', value)); $('values-options').append(label);
      }
      $('diary-date').value = state.today; $('diary-date').max = state.today;
      $('activity').replaceChildren(); state.activities.forEach(item => { const option = element('option', '', item.name); option.value = item.id; $('activity').append(option); });
      render();
    } catch(e) { message(e.message, true); }
  }
  init();
  return { show, refresh: load };
}
