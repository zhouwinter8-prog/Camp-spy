const $ = id => document.getElementById(id);
function el(tag, className, text) { const e = document.createElement(tag); if (className) e.className = className; if (text !== undefined) e.textContent = text; return e; }
export function initSettings({ api, onChange }) {
  let metadata;
  const message = (text, error = false) => { $('settings-notice').textContent = text; $('settings-notice').classList.toggle('error', error); };
  function populate(id, options, value) {
    $(id).replaceChildren(); options.forEach(item => { const option = el('option', '', item.name); option.value = item.id; $(id).append(option); }); $(id).value = value;
  }
  function render() {
    const { settings, personalities, chatStyles, modules } = metadata;
    $('setting-name').value = settings.companion.name;
    populate('setting-personality', personalities, settings.companion.personality);
    populate('setting-style', chatStyles, settings.companion.chatStyle);
    $('setting-history').value = settings.generation.historyMessages;
    $('setting-tokens').value = settings.generation.maxTokens;
    $('setting-timeout').value = settings.generation.timeoutSeconds;
    $('setting-temperature').value = settings.generation.temperature;
    $('setting-warm-style').checked = settings.warmStyle.enabled;
    $('setting-continuity').checked = settings.continuity.enabled;
    $('setting-empathy').checked = settings.empathy.enabled;
    $('setting-empathy-count').value = String(settings.empathy.topK);
    if (metadata.dataset) {
      const d = metadata.dataset;
      $('empathy-status').textContent = d.available ? `已就绪 · ${d.examples.toLocaleString()} 组可检索训练示例 · ${d.emotions} 类情绪 · ${d.method}` : d.error;
      $('empathy-splits').replaceChildren();
      for (const [split, details] of Object.entries(d.splits)) {
        const row = el('div', 'dataset-split'); row.append(el('strong', '', split === 'train' ? '训练集 · 用于检索' : split === 'valid' ? '验证集 · 保留' : '测试集 · 保留'), el('span', '', `${details.conversations.toLocaleString()} 段对话 / ${details.utterances.toLocaleString()} 条话语`)); $('empathy-splits').append(row);
      }
    }
    $('module-settings-list').replaceChildren();
    modules.forEach(item => {
      const row = el('div', 'module-setting');
      const label = el('label', 'module-toggle'); const check = el('input'); check.type = 'checkbox'; check.name = 'module-' + item.id; check.checked = settings.modules[item.id]; check.disabled = item.status === 'planned';
      label.append(check, el('span', '', item.name));
      row.append(label, el('span', 'module-status', item.status === 'planned' ? '待开发' : '部分实现'), el('p', 'space-caption', item.detail));
      $('module-settings-list').append(row);
    });
    if (metadata.model) $('settings-model').textContent = `${metadata.model.name} · ${metadata.model.protocol}\n${metadata.model.baseUrl}\n${metadata.model.configured ? 'API 凭据已配置' : '等待配置 API 凭据'}`;
  }
  async function load() {
    try { metadata = await api('/api/settings'); render(); const d = await api('/api/psydial'); $('psydial-status').textContent = d.available ? `PsyDial D4 已准备 · ${d.dialogues} 段去重对话 · 平均 ${d.meanMessages} 条消息 · 已按整段对话划分训练/验证/测试。未训练模型权重。` : 'PsyDial 数据尚未准备。'; const safety = await api('/api/safety/status'); const c = safety.dataset; $('safety-dataset-status').textContent = c.available ? `CRADLE-Dialogue 已准备 · 训练 ${c.splits.train.dialogues} 段 / 验证 ${c.splits.validation.dialogues} 段 / 测试 ${c.splits.test.dialogues} 段（保留）。英文语料；中文效果需独立验证。` : 'CRADLE 数据尚未准备；基础页面提醒已可用。'; $('safety-notification-status').textContent = safety.notification?.enabled ? '手机提醒已启用：仅明确的当前眼前危险会向已配置的联系人发送 P1 通知；不包含对话内容，网关受理不代表手机送达。需要关闭时将 CRISIS_ALERT_ENABLED 设为 false 并重启 API。' : '手机提醒当前关闭。启用需先配置网关 API Key 和手机推送渠道，并确认本人选择启用、通知接收者同意；详见 SAFETY.md。'; await onChange(metadata.settings); } catch(e) { message(e.message, true); }
  }
  document.querySelector('[data-view="settings"]').addEventListener('click', load);
  $('settings-form').onsubmit = async event => {
    event.preventDefault(); $('settings-save').disabled = true;
    try {
      const modules = Object.fromEntries(metadata.modules.map(m => [m.id, document.querySelector(`[name="module-${m.id}"]`).checked]));
      const result = await api('/api/settings', 'PUT', {
        companion: { name: $('setting-name').value, personality: $('setting-personality').value, chatStyle: $('setting-style').value },
        generation: { historyMessages: Number($('setting-history').value), maxTokens: Number($('setting-tokens').value), timeoutSeconds: Number($('setting-timeout').value), temperature: Number($('setting-temperature').value) }, modules,
        continuity: { enabled: $('setting-continuity').checked },
        warmStyle: { enabled: $('setting-warm-style').checked },
        empathy: { enabled: $('setting-empathy').checked, topK: Number($('setting-empathy-count').value) }
      });
      metadata = { ...metadata, ...result }; render(); await onChange(result.settings); message('配置已保存，下次回复使用新设置。');
    } catch(e) { message(e.message, true); } finally { $('settings-save').disabled = false; }
  };
  $('empathy-search').onclick = async () => {
    $('empathy-search').disabled = true; $('empathy-examples').replaceChildren();
    try {
      const result = await api('/api/empathy/search', 'POST', { text: $('empathy-query').value });
      if (!result.examples.length) $('empathy-examples').append(el('p', 'space-caption', '没有匹配到合适的关键词，聊天仍会正常进行。'));
      for (const item of result.examples) {
        const row = el('article', 'space-entry'); row.append(el('div', 'entry-title', `${item.split} · ${item.conv_id} · ${item.emotion}`), el('p', '', '情境：' + item.user), el('p', '', '倾听者：' + item.assistant)); $('empathy-examples').append(row);
      }
    } catch(e) { $('empathy-examples').append(el('p', 'space-caption', e.message)); } finally { $('empathy-search').disabled = false; }
  };
  load();
}
