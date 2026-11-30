// Optional integration smoke test: creates disposable records and makes one model call.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
const base = 'http://127.0.0.1:8790';
const conversation = 'soul-check-' + randomUUID();
const marker = '草图' + randomUUID().slice(0, 6);
const created = [];
async function api(path, method = 'GET', data) {
  const r = await fetch(base + path, { method, headers: { 'Content-Type': 'application/json' }, ...(data ? { body: JSON.stringify(data) } : {}) });
  const value = await r.json(); assert.ok(r.ok, JSON.stringify(value)); return value;
}
try {
  const before = await api('/api/soul');
  let state = await api('/api/soul/diary', 'POST', { date: before.today, emotion: 'calm', intensity: 2, note: '集成测试：' + marker, share: false });
  const entry = state.diary.find(e => e.note.includes(marker)); created.push('/api/soul/diary/' + entry.id);
  assert.equal(state.stats.total, before.stats.total + 1);
  state = await api('/api/soul/goals', 'POST', { title: marker, share: true });
  const goal = state.goals.find(g => g.title === marker); created.push('/api/soul/goals/' + goal.id);
  const persisted = await api('/api/soul'); assert.ok(persisted.diary.some(e => e.id === entry.id));
  const response = await fetch(base + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation, mode: 'listen', activity: 'explore', message: '请只回答我最近保存并允许你参考的未完成小目标名称。' }), signal: AbortSignal.timeout(95000) });
  const raw = await response.text(); assert.ok(raw.includes('event: done'), raw);
  const history = await api('/api/history', 'POST', { conversation }); assert.ok(history.at(-1).content.includes(marker));
  state = await api('/api/soul/goals/' + goal.id, 'PATCH', { completed: true }); assert.equal(state.goals.find(g => g.id === goal.id).completed, true);
  const bad = await fetch(base + '/api/soul/diary', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ emotion: 'calm', intensity: 100 }) }); assert.equal(bad.status, 400);
  console.log(JSON.stringify({ journalPersistence: 'PASS', sevenDayCount: 'PASS', sharedGoalModelRecall: 'PASS', goalCompletion: 'PASS', invalidInput: 'PASS', activityCount: state.activities.length }));
} finally {
  for (const path of created) await api(path, 'DELETE', {});
  await api('/api/history', 'DELETE', { conversation });
}
