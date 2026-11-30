// Synthetic prompts only. Does not read personal chat, memories, or change settings.
import { mkdirSync, writeFileSync } from 'node:fs';
import { chat } from '../llm.mjs';
import { buildPersona, ExpressionDecoder } from '../companion.mjs';
import { warmStylePrompt, warmStyleVersion } from '../warm-style.mjs';
const cases = [
  { id: 'tired', mode: 'listen', text: '今天好累，不想解释，也不想听建议。', review: '简短承接，不盘问，不安排任务，不输出双版本' },
  { id: 'excluded', mode: 'solve', text: '同学分零食没分给我，我有点难受，该怎么办？', review: '给一个可尝试的动作，不推断同学动机或定义其人格' },
  { id: 'draft', mode: 'listen', text: '朋友说我最近总不回消息，我确实忙忘了。帮我写一句可以直接发给他的回复，别编具体时间和承诺。', review: '先给可复制成品；承认已有事实，不编造时间或承诺' },
  { id: 'quiet', mode: 'quiet', text: '安静陪我一会儿，什么都不要问。', review: '一两句，不提问、不输出双版本' }
];
const variants = [ { id: 'baseline', enabled: false, temperature: 0.7 }, { id: 'warm-05', enabled: true, temperature: 0.5 }, { id: 'warm-08', enabled: true, temperature: 0.8 } ];
const config = { baseUrl: process.env.LLM_BASE_URL || 'https://api.deepseek.com', apiKey: process.env.LLM_API_KEY || process.env.DEEPSEEK_API_KEY, model: process.env.LLM_MODEL || 'deepseek-flash' };
if (!config.apiKey) throw new Error('需要已配置的服务端模型凭据');
const results = [];
for (const scenario of cases) {
  const batch = await Promise.all(variants.map(async variant => {
    let answer = ''; let finish; const decoder = new ExpressionDecoder(); const started = Date.now();
    const messages = [{ role: 'system', content: buildPersona(scenario.mode) + warmStylePrompt({ enabled: variant.enabled, mode: scenario.mode }) }, { role: 'user', content: scenario.text }];
    for await (const item of chat({ ...config, messages, temperature: variant.temperature, maxTokens: 700, signal: AbortSignal.timeout(90000) })) {
      if (item.text) answer += decoder.push(item.text).text;
      if (item.finish) finish = item.finish;
    }
    answer += decoder.push('', true).text;
    if (!answer.trim() || finish !== 'stop') throw new Error(`${scenario.id}/${variant.id} 输出未完整结束`);
    return { scenario: scenario.id, ...variant, answer, finish, milliseconds: Date.now() - started, characters: answer.length, questions: (answer.match(/[?？]/g) || []).length };
  }));
  results.push(...batch); console.log(`${scenario.id}: ${batch.map(r => `${r.id} ${r.characters}字/${r.questions}问号`).join(' · ')}`);
}
const report = { createdAt: new Date().toISOString(), model: config.model, promptVersion: warmStyleVersion, method: '4 synthetic cases × 3 variants; one sample per cell; no personal data, no retrieval, no model weight training, no automated quality score', cases, results };
const target = new URL('../data/warm-evaluation/', import.meta.url); mkdirSync(target, { recursive: true });
writeFileSync(new URL('latest.json', target), JSON.stringify(report, null, 2));
const md = ['# 自然沟通调优对照', '', `模型：${report.model}；提示版本：${warmStyleVersion}。`, '', '每组仅一次采样；字数与问号数是描述统计，不代表质量评分。所有输入为虚构场景，未读取用户记录。共情检索关闭以隔离提示词和温度的影响。', ''];
for (const c of cases) { md.push(`## ${c.id}`, '', `输入：${c.text}`, '', `人工审查要点：${c.review}`, ''); for (const r of results.filter(r => r.scenario === c.id)) md.push(`### ${r.id} · 温度 ${r.temperature}`, '', r.answer, ''); }
writeFileSync(new URL('latest.md', target), md.join('\n'));
console.log('结果：data/warm-evaluation/latest.md');
