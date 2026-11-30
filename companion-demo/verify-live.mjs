// Optional integration check against a running demo. Makes one paid model request.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
const base = 'http://127.0.0.1:8790';
const conversation = 'verify-' + randomUUID();
const token = '松果' + randomUUID().slice(0, 6);
let memoryId;
async function api(path, method = 'GET', data) {
  const r = await fetch(base + path, { method, headers: { 'Content-Type': 'application/json' }, ...(data ? { body: JSON.stringify(data) } : {}) });
  assert.ok(r.ok, `HTTP ${r.status}`); return r.json();
}
try {
  const status = await api('/api/status'); assert.ok(status.configured);
  const added = await api('/api/memories', 'POST', { content: `集成测试临时偏好：我的项目代号是${token}。` });
  memoryId = added.find(m => m.content.includes(token)).id;
  const r = await fetch(base + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation, message: '请只回答我保存的项目代号。' }), signal: AbortSignal.timeout(95000) });
  assert.equal(r.status, 200); const raw = await r.text();
  assert.ok(raw.includes('event: done'), raw);
  const history = await api('/api/history', 'POST', { conversation });
  assert.equal(history.length, 2); assert.ok(history[1].content.includes(token));
  const blocked = await fetch(base + '/api/memories', { headers: { Origin: 'https://untrusted.example' } }); assert.equal(blocked.status, 403);
  const abortConversation = conversation + '-abort';
  const abort = new AbortController();
  const streaming = await fetch(base + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation: abortConversation, message: '请用很长一段话介绍你自己。' }), signal: abort.signal });
  assert.equal(streaming.status, 200); await streaming.body.getReader().read(); abort.abort();
  assert.equal((await api('/api/history', 'POST', { conversation: abortConversation })).length, 0);
  console.log(JSON.stringify({ model: status.model, liveStream: 'PASS', memoryRecall: 'PASS', persistedTurns: 'PASS', crossOriginBlocked: 'PASS', cancellationNotPersisted: 'PASS' }));
} finally {
  if (memoryId) await api('/api/memories/' + memoryId, 'DELETE');
  await api('/api/history', 'DELETE', { conversation });
}
