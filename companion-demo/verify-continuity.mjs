import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { randomUUID } from 'node:crypto';
import { fileURLToPath } from 'node:url';
const conversation = 'continuity-check-' + randomUUID(); const base = 'http://127.0.0.1:8790';
const db = new DatabaseSync(fileURLToPath(new URL('./data/companion.sqlite', import.meta.url)));
try {
  const state = await (await fetch(base + '/api/settings')).json(); assert.equal(state.settings.continuity.enabled, true);
  const insert = db.prepare('INSERT INTO messages(conversation,role,content) VALUES(?,?,?)');
  db.exec('BEGIN');
  insert.run(conversation, 'user', '我在做陶瓷小夜灯，周六下午三点展示。'); insert.run(conversation, 'assistant', '听起来是个很用心的项目。');
  for (let i = 0; i < 28; i++) { insert.run(conversation, 'user', `第${i + 1}条散步小记。`); insert.run(conversation, 'assistant', '嗯，收好这个小片段。'); }
  db.exec('COMMIT');
  const response = await fetch(base + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation, message: '我之前说的项目是什么，什么时候展示？', mode: 'listen' }), signal: AbortSignal.timeout(120000) });
  assert.ok(response.ok); const raw = await response.text(); const events = raw.split('\n\n').filter(Boolean).map(block => ({ type: block.split('\n')[0].slice(7), value: JSON.parse(block.split('\ndata: ')[1]) }));
  assert.ok(events.some(e => e.type === 'done'), raw);
  const context = events.find(e => e.type === 'context').value;
  assert.ok(context.earlierQuotes > 0); assert.ok(context.recentMessages <= state.settings.generation.historyMessages);
  const answer = events.filter(e => e.type === 'delta').map(e => e.value.text).join(''); assert.ok(answer.includes('陶瓷')); assert.ok(/周六|星期六/.test(answer));
  console.log(JSON.stringify({ routeContext: 'PASS', earlierQuote: 'PASS', isolatedConversation: conversation, context, answer }, null, 2));
} finally {
  if (db.isTransaction) db.exec('ROLLBACK'); db.close();
  await fetch(base + '/api/history', { method: 'DELETE', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation }) });
}
