export const personalities = {
  warm: { label: '温暖贴心', prompt: '温柔细心，重视具体的感受与小事。' },
  lively: { label: '活泼开朗', prompt: '有活力，表达轻快，不过度兴奋或频繁使用感叹号。' },
  calm: { label: '沉稳内敛', prompt: '沉静可靠，善于倾听，允许留白。' },
  humorous: { label: '幽默风趣', prompt: '带一点善意的幽默，不拿用户的困境开玩笑。' },
  wise: { label: '睿智温和', prompt: '善于用简单比喻帮助理解，不居高临下。' }
};
export const chatStyles = {
  friendly: { label: '亲切自然', prompt: '像熟悉的伙伴一样自然交流。' },
  professional: { label: '清晰严谨', prompt: '表达清楚、准确、简洁。' },
  literary: { label: '温柔文艺', prompt: '偶尔使用简短意象，避免堆砌辞藻。' },
  casual: { label: '轻松口语', prompt: '使用轻松口语，不用客服套话。' }
};
export const moduleDefinitions = [
  { id: 'diary', name: '情绪日记', status: 'partial', detail: '手动记录、强度、备注；尚无聊天自动提取' },
  { id: 'emotionAnalysis', name: '情感分析', status: 'partial', detail: '七日记录与心情分布；趋势洞察待开发' },
  { id: 'socialShare', name: '社交分享', status: 'planned', detail: '情绪卡片、成就分享待开发' },
  { id: 'exploration', name: '自我探索', status: 'partial', detail: '价值偏好、相处设置、探索对话；MBTI 待开发' },
  { id: 'thinking', name: '思维训练', status: 'partial', detail: '模型对话练习；分类题库与进度待开发', activity: 'thinking' },
  { id: 'social', name: '社交连接', status: 'planned', detail: '朋友圈、社群、数字人社交待开发' },
  { id: 'content', name: '内容创作', status: 'partial', detail: '真实模型创作；独立作品库待开发', activity: 'creative' },
  { id: 'leisure', name: '休闲互动', status: 'partial', detail: '模型文字游戏；独立计分待开发', activity: 'leisure' },
  { id: 'learning', name: '知识学习', status: 'partial', detail: '模型学习对话；课程与进度待开发', activity: 'learning' },
  { id: 'health', name: '健康管理', status: 'planned', detail: '睡眠、运动记录待开发' },
  { id: 'daily', name: '日常管理', status: 'partial', detail: '小目标持久保存；日程、习惯待开发' }
];
export const defaults = {
  companion: { name: '小棘', personality: 'warm', chatStyle: 'friendly' },
  generation: { historyMessages: 24, maxTokens: 700, timeoutSeconds: 90, temperature: 0.8 },
  warmStyle: { enabled: true },
  continuity: { enabled: true },
  empathy: { enabled: true, topK: 2 },
  modules: Object.fromEntries(moduleDefinitions.map(m => [m.id, m.status !== 'planned']))
};
export function validateSettings(input) {
  if (!input || typeof input !== 'object') throw new Error('配置格式无效');
  const companion = input.companion || {}; const generation = input.generation || {};
  if (typeof companion.name !== 'string' || !/^[\p{L}\p{N} ·_-]{1,24}$/u.test(companion.name.trim())) throw new Error('伙伴名称需为 1–24 字，可使用文字、数字和空格');
  if (!Object.hasOwn(personalities, companion.personality) || !Object.hasOwn(chatStyles, companion.chatStyle)) throw new Error('请选择有效的性格和聊天风格');
  for (const [key, min, max] of [['historyMessages', 6, 80], ['maxTokens', 128, 2048], ['timeoutSeconds', 10, 120]]) {
    if (!Number.isInteger(generation[key]) || generation[key] < min || generation[key] > max) throw new Error(`${key} 需为 ${min}–${max} 的整数`);
  }
  if (generation.historyMessages % 2) throw new Error('历史消息数需为偶数，以保留完整的用户与伙伴对话');
  const temperature = generation.temperature ?? defaults.generation.temperature;
  if (typeof temperature !== 'number' || !Number.isFinite(temperature) || temperature < 0 || temperature > 2) throw new Error('回复温度需为 0–2 的数字');
  const warmStyle = input.warmStyle || defaults.warmStyle;
  if (typeof warmStyle.enabled !== 'boolean') throw new Error('自然沟通开关格式无效');
  const continuity = input.continuity || defaults.continuity;
  if (typeof continuity.enabled !== 'boolean') throw new Error('长对话衔接开关格式无效');
  const modules = {};
  const empathy = input.empathy || defaults.empathy;
  if (typeof empathy.enabled !== 'boolean' || !Number.isInteger(empathy.topK) || empathy.topK < 1 || empathy.topK > 3) throw new Error('共情示例数量需为 1–3 的整数');
  for (const m of moduleDefinitions) {
    const enabled = input.modules?.[m.id];
    if (typeof enabled !== 'boolean') throw new Error('模块开关格式无效');
    if (m.status === 'planned' && enabled) throw new Error(`${m.name}待开发，暂不能启用`);
    modules[m.id] = enabled;
  }
  return { companion: { name: companion.name.trim(), personality: companion.personality, chatStyle: companion.chatStyle }, generation: { historyMessages: generation.historyMessages, maxTokens: generation.maxTokens, timeoutSeconds: generation.timeoutSeconds, temperature }, warmStyle: { enabled: warmStyle.enabled }, continuity: { enabled: continuity.enabled }, empathy: { enabled: empathy.enabled, topK: empathy.topK }, modules };
}
export function createSettingsStore(db) {
  db.exec('CREATE TABLE IF NOT EXISTS runtime_settings(id INTEGER PRIMARY KEY CHECK(id=1), content TEXT NOT NULL)');
  function get() {
    const row = db.prepare('SELECT content FROM runtime_settings WHERE id=1').get();
    if (!row) return structuredClone(defaults);
    const value = JSON.parse(row.content);
    return { companion: { ...defaults.companion, ...value.companion }, generation: { ...defaults.generation, ...value.generation }, warmStyle: { ...defaults.warmStyle, ...value.warmStyle }, continuity: { ...defaults.continuity, ...value.continuity }, empathy: { ...defaults.empathy, ...value.empathy }, modules: { ...defaults.modules, ...value.modules } };
  }
  function save(input) { const value = validateSettings(input); db.prepare('INSERT INTO runtime_settings VALUES(1,?) ON CONFLICT(id) DO UPDATE SET content=excluded.content').run(JSON.stringify(value)); return get(); }
  return { get, save, enabled: id => get().modules[id] === true, catalog: () => ({ settings: get(), personalities: Object.entries(personalities).map(([id, p]) => ({ id, name: p.label })), chatStyles: Object.entries(chatStyles).map(([id, p]) => ({ id, name: p.label })), modules: moduleDefinitions }) };
}
export function activityEnabled(activity, settings) {
  if (activity === 'explore') return settings.modules.exploration;
  const module = moduleDefinitions.find(m => m.activity === activity);
  return module ? settings.modules[module.id] : activity === 'companion';
}
