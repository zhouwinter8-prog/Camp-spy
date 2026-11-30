// Two real model requests in an isolated conversation; no model-weight training.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
const base = 'http://127.0.0.1:8790';
const conversation = 'empathy-check-' + randomUUID();
async function api(path, method = 'GET', input) {
  const r = await fetch(base + path, { method, headers: { 'Content-Type': 'application/json' }, ...(input ? { body: JSON.stringify(input) } : {}) });
  const value = await r.json(); assert.ok(r.ok); return value;
}
async function turn(message, mode) {
  const r = await fetch(base + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation, message, mode }), signal: AbortSignal.timeout(125000) });
  assert.equal(r.status, 200); const raw = await r.text(); assert.ok(raw.includes('event: done'), raw);
  return raw.split('\n\n').filter(Boolean).map(block => ({ type: block.split('\n')[0].slice(7), value: JSON.parse(block.split('\ndata: ')[1]) }));
}
try {
  const status = await api('/api/empathy'); assert.equal(status.available, true); assert.equal(status.weightTraining, false);
  const settings = await api('/api/settings'); assert.equal(settings.dataset.examples, 6181);
  const events = await turn('到了新班级一直交不到朋友，感觉很孤独。先听我说，不用急着给建议。', 'listen');
  const empathy = events.find(e => e.type === 'empathy').value;
  if (settings.settings.empathy.enabled) { assert.ok(empathy.count > 0); assert.ok(empathy.sources.every(e => e.split === 'train')); }
  const answer = events.filter(e => e.type === 'delta').map(e => e.value.text).join(''); assert.ok(/[\u4e00-\u9fff]/.test(answer)); assert.ok(!answer.includes('[['));
  const quiet = await turn('我想安静待一会儿，不用问问题。', 'quiet'); assert.equal(quiet.find(e => e.type === 'empathy').value.count, 0);
  console.log(JSON.stringify({ configured: 'PASS', trainOnlyRetrieval: 'PASS', examplesUsed: empathy.count, chineseReply: answer, quietModeSkipsExamples: 'PASS', weightTraining: false }, null, 2));
} finally { await api('/api/history', 'DELETE', { conversation }); }
