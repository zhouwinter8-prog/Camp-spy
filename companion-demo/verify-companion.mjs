// Optional paid smoke test. Uses isolated conversations and removes its own test data.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
const base = 'http://127.0.0.1:8790';
const prefix = 'companion-test-' + randomUUID();
const ids = [];
const marker = '青苔' + randomUUID().slice(0, 5);
async function api(path, method = 'GET', data) {
  const r = await fetch(base + path, { method, headers: { 'Content-Type': 'application/json' }, ...(data ? { body: JSON.stringify(data) } : {}) });
  assert.ok(r.ok); return r.json();
}
async function turn(suffix, message, mode) {
  const conversation = prefix + suffix; if (!ids.includes(conversation)) ids.push(conversation);
  const r = await fetch(base + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation, message, mode }), signal: AbortSignal.timeout(95000) });
  const raw = await r.text(); assert.ok(raw.includes('event: done'), raw);
  const events = raw.split('\n\n').filter(Boolean).map(block => ({ type: block.split('\n')[0].slice(7), data: JSON.parse(block.split('\ndata: ')[1]) }));
  const text = events.filter(e => e.type === 'delta').map(e => e.data.text).join('').trim();
  assert.ok(text); assert.ok(!text.includes('[['));
  assert.ok(events.some(e => e.type === 'expression'));
  return { text, done: events.find(e => e.type === 'done').data };
}
try {
  const quiet = await turn('-quiet', '今天很累，不想解释，也不想回答问题，陪我静静。', 'quiet');
  assert.ok(!/[？?]/.test(quiet.text), quiet.text);
  const help = await turn('-help', '同学玩卡牌不带我，怎么办？', 'listen');
  const memory = await turn('-memory', `记住：我的测试项目代号是${marker}`, 'listen');
  assert.ok(memory.done.memorySaved);
  const remembered = await api('/api/memories'); assert.ok(remembered.some(m => m.content.includes(marker)));
  console.log(JSON.stringify({ quiet: quiet.text, practicalHelp: help.text, explicitMemory: 'PASS', expressionProtocol: 'PASS' }, null, 2));
} finally {
  const memories = await api('/api/memories');
  for (const m of memories.filter(m => m.content.includes(marker))) await api('/api/memories/' + m.id, 'DELETE');
  for (const conversation of ids) await api('/api/history', 'DELETE', { conversation });
}
