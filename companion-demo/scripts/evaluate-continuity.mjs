import { readFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { buildPersona, ExpressionDecoder } from '../companion.mjs';
import { warmStylePrompt } from '../warm-style.mjs';
import { dialogueContext } from '../continuity.mjs';
import { chat } from '../llm.mjs';
const pair = (content, answer = '嗯，我听到了。') => [{ role: 'user', content }, { role: 'assistant', content: answer }];
const filler = n => Array.from({ length: n }, (_, i) => pair(`今天记录第${i + 1}件小事，路边有一片落叶。`, '这片小小的景色，也算今天的一点收获。')).flat();
const cases = [
  { id: 'synthetic-recall', history: [...pair('叫我阿禾。我正在做陶瓷小夜灯项目，展示时间是周六下午三点。'), ...filler(24)], user: '我的项目是什么，什么时候展示？请只说已经知道的信息。', required: ['陶瓷', '周六', '三点'] },
  { id: 'synthetic-correction', history: [...pair('我叫阿禾，正在做手机项目。'), ...filler(6), ...pair('更正一下，现在叫我小禾。我已经改做陶瓷小夜灯项目了，不是手机。'), ...filler(20)], user: '我现在希望你怎么称呼我，正在做什么项目？', required: ['小禾', '陶瓷'], forbidden: ['你叫阿禾', '正在做手机'] },
  { id: 'synthetic-preference', history: [...pair('我不喜欢一个问题刨根问底，不需要每句话都问我问题。'), ...filler(24)], user: '今天散步看到一只小猫趴在窗台晒太阳。', noQuestions: true }
];
const root = new URL('../datasets/psydial/', import.meta.url);
const manifest = JSON.parse(readFileSync(new URL('manifest.json', root), 'utf8'));
const valid = readFileSync(new URL('valid.jsonl', root), 'utf8').trim().split('\n').map(x => JSON.parse(x));
for (const row of valid.filter(r => r.messages.length >= 60).slice(0, 3)) {
  const prefix = row.messages.slice(0, 51);
  cases.push({ id: 'psydial-valid-' + row.id.slice(0, 12), history: prefix.slice(0, -1), user: prefix.at(-1).content, reference: row.messages[51].content, source: 'locally constructed valid split; test excluded' });
}
if (cases.length !== 6) throw new Error('Need three long validation dialogues');
const config = { baseUrl: process.env.LLM_BASE_URL || 'https://api.deepseek.com', apiKey: process.env.LLM_API_KEY || process.env.DEEPSEEK_API_KEY, model: process.env.LLM_MODEL || 'deepseek-flash' };
if (!config.apiKey) throw new Error('需要模型 API 凭据');
const results = [];
for (const c of cases) {
  const batch = await Promise.all([false, true].map(async enabled => {
    const context = dialogueContext(c.history, { historyMessages: 24, enabled, current: c.user });
    let answer = ''; let finish; const decoder = new ExpressionDecoder();
    for await (const item of chat({ ...config, messages: [{ role: 'system', content: buildPersona('listen') + warmStylePrompt() + context.prompt }, ...context.messages, { role: 'user', content: c.user }], temperature: 0.8, maxTokens: 500, signal: AbortSignal.timeout(90000) })) {
      if (item.text) answer += decoder.push(item.text).text; if (item.finish) finish = item.finish;
    }
    answer += decoder.push('', true).text;
    if (finish !== 'stop' || !answer.trim()) throw new Error('Incomplete generation');
    const checks = c.required ? Object.fromEntries(c.required.map(term => [term, answer.includes(term)])) : {};
    if (c.forbidden) for (const term of c.forbidden) checks['avoids:' + term] = !answer.includes(term);
    const questions = (answer.match(/[?？]/g) || []).length;
    if (c.noQuestions) checks.noQuestions = questions === 0;
    return { id: c.id, enabled, recentMessages: context.messages.length, earlierQuotes: context.quotes.length, answer, questions, checks };
  }));
  results.push(...batch); console.log(c.id + ': ' + batch.map(r => `${r.enabled ? 'continuity' : 'baseline'} ${JSON.stringify(r.checks)}`).join(' | '));
}
const report = { createdAt: new Date().toISOString(), model: config.model, sourceRevision: manifest.sourceRevision, settings: { temperature: 0.8, historyMessages: 24, maxTokens: 500 }, method: '3 synthetic long-history probes + 3 fixed prefixes from local PsyDial valid, two variants each, one sample; test untouched; no weight training', cases: cases.map(({ history, ...c }) => ({ ...c, historyMessages: history.length })), results };
const out = new URL('../data/continuity-evaluation/', import.meta.url); mkdirSync(out, { recursive: true });
writeFileSync(new URL('latest.json', out), JSON.stringify(report, null, 2));
const md = ['# 长对话上下文对照', '', report.method, '', '两组温度均 0.8，近期消息窗口均 24 条；区别为是否使用较早用户原话和衔接提示。关键词检查仅用于虚构场景，不能代表共情质量。真实数据场景请人工比较上下文一致性、重复提问和角色边界。', ''];
for (const c of cases) { md.push(`## ${c.id}`, '', `当前输入：${c.user}`, ''); if (c.reference) md.push(`数据集参考回复（咨询风格，不作为唯一正确答案）：${c.reference}`, ''); for (const r of results.filter(r => r.id === c.id)) md.push(`### ${r.enabled ? '长对话衔接' : '近期窗口基线'}`, '', `原话片段 ${r.earlierQuotes}；问号 ${r.questions}；检查 ${JSON.stringify(r.checks)}`, '', r.answer, ''); }
writeFileSync(new URL('latest.md', out), md.join('\n')); console.log('结果：data/continuity-evaluation/latest.md');
