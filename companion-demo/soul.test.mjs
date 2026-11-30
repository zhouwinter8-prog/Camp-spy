import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { createSoulStore, localDate, summarize, validateDiary } from './soul.mjs';

test('Shanghai date crosses UTC day and seven-day summaries exclude old and future records', () => {
  const now = new Date('2026-11-20T16:30:00Z');
  assert.equal(localDate(now), '2026-11-21');
  const stats = summarize([{ date: '2026-11-14', emotion: 'sad' }, { date: '2026-11-15', emotion: 'calm', intensity: 2 }, { date: '2026-11-21', emotion: 'happy', intensity: 4 }, { date: '2026-11-22', emotion: 'happy' }], now);
  assert.equal(stats.from, '2026-11-15'); assert.equal(stats.total, 2); assert.equal(stats.days.length, 7);
  assert.equal(stats.days[1].count, 0); assert.equal(stats.distribution.reduce((n, e) => n + e.count, 0), 2);
});
test('diary rejects invalid dates, unknown labels, fractional intensity and future dates', () => {
  const data = { emotion: 'happy', intensity: 3, date: '2026-11-20' }; const now = new Date('2026-11-20T10:00:00Z');
  assert.equal(validateDiary(data, now).share, false);
  for (const patch of [{ emotion: 'diagnosis' }, { intensity: 2.5 }, { intensity: 0 }, { date: '2026-02-31' }, { date: '2026-11-21' }]) assert.throws(() => validateDiary({ ...data, ...patch }, now));
});
test('journal, goals and profile persist; only explicitly shared records enter model context', () => {
  const db = new DatabaseSync(':memory:'); const store = createSoulStore(db, () => new Date('2026-11-20T10:00:00Z'));
  try {
    let result = store.handle('POST', '/api/soul/diary', { emotion: 'sad', intensity: 4, note: 'PRIVATE_DIARY' });
    const diaryId = result.data.diary[0].id;
    result = store.handle('POST', '/api/soul/goals', { title: 'PRIVATE_GOAL' }); const goalId = result.data.goals[0].id;
    store.handle('PUT', '/api/soul/profile', { nickname: 'PRIVATE_NAME', style: 'brief', values: ['自由'], share: false });
    assert.ok(!store.context('learning').includes('PRIVATE_'));
    store.handle('PATCH', '/api/soul/diary/' + diaryId, { share: true });
    store.handle('PATCH', '/api/soul/goals/' + goalId, { share: true });
    assert.ok(store.context('learning').includes('PRIVATE_DIARY')); assert.ok(store.context('learning').includes('PRIVATE_GOAL'));
    store.handle('PATCH', '/api/soul/goals/' + goalId, { completed: true });
    assert.ok(!store.context('learning').includes('PRIVATE_GOAL'));
    store.handle('PATCH', '/api/soul/diary/' + diaryId, { share: false }); assert.ok(!store.context('learning').includes('PRIVATE_DIARY'));
    assert.equal(createSoulStore(db).handle('GET', '/api/soul').data.goals[0].completed, true);
    store.handle('DELETE', '/api/soul/diary/' + diaryId); assert.equal(store.handle('GET', '/api/soul').data.diary.length, 0);
    assert.equal(store.handle('DELETE', '/api/soul/goals/missing').status, 404);
    assert.throws(() => store.handle('PUT', '/api/soul/profile', { nickname: '', style: 'brief', values: ['unknown'], share: true }));
  } finally { db.close(); }
});
