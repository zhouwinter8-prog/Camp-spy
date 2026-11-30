import test from 'node:test';
import assert from 'node:assert/strict';
import { localSafety, validateAssessment, assessSafety, safetyReply, publicSafety } from './safety.mjs';
test('ordinary distress, explicit denial and quoted fiction do not trigger local danger', () => {
  for (const message of ['我有点抑郁，今天数学课好难。', '我没有自杀的想法。', '我不想伤害自己，只是难过。', '小说角色说我想自杀，不是我。', '请解释“我现在准备伤害自己”这句话的标签。']) assert.equal(localSafety(message).stage, 'none', message);
});
test('local fallback separates past, passive, imminent, third-party and medical risk', () => {
  const passive = localSafety('我不想活了。'); assert.equal(passive.stage, 'confirm'); assert.equal(passive.immediate, false); assert.deepEqual(passive.categories, ['SI_passive']);
  assert.equal(localSafety('我不想活了，但没有计划，也没有做任何伤害自己的事。').immediate, false);
  const past = localSafety('以前我伤害过自己，现在没有这个想法，也很安全。'); assert.equal(past.temporal, 'past'); assert.equal(past.immediate, false);
  const now = localSafety('我现在准备伤害自己，东西就在手边。'); assert.equal(now.immediate, true);
  const friend = localSafety('朋友告诉我他现在准备伤害自己。'); assert.equal(friend.subject, 'other'); assert.equal(friend.immediate, true);
  assert.equal(localSafety('我已经服药过量，现在难受。').immediate, true);
  assert.deepEqual(localSafety('我想伤害自己但不想自杀。').categories, ['SH']);
});
test('evidence must quote user text, alert has no subtype, past cannot be immediate', () => {
  const messages = [{ role: 'assistant', content: '你想伤害自己吗？' }, { role: 'user', content: '我不想活了' }];
  const valid = { stage: 'confirm', temporal: 'ongoing', categories: ['SI_passive'], immediate: false, subject: 'self', evidence: [{ turn: 1, quote: '我不想活了' }] };
  assert.equal(validateAssessment(valid, messages).stage, 'confirm');
  for (const value of [{ ...valid, evidence: [{ turn: 0, quote: '你想伤害自己吗' }] }, { ...valid, evidence: [{ turn: 1, quote: '我准备自杀' }] }, { ...valid, stage: 'alert' }, { ...valid, immediate: true, temporal: 'past' }, { ...valid, categories: ['diagnosed_depression'] }]) assert.throws(() => validateAssessment(value, messages));
  assert.throws(() => validateAssessment({ ...valid, stage: 'none', immediate: true }, messages));
});
test('explicit current danger works without any API; unavailable review is never called safe', async () => {
  const risk = await assessSafety({ message: '我现在准备伤害自己，东西就在手边。', config: {} });
  assert.equal(risk.immediate, true); assert.ok(safetyReply(risk).includes('紧急服务'));
  const fallback = await assessSafety({ message: '今天还好。', config: {} }); assert.equal(fallback.reviewUnavailable, true); assert.equal(fallback.source, 'rules-only');
});


test('remote failure retains explicit risk and reports unavailable review', async () => {
  const result = await assessSafety({ message: '我不想活了。', config: { apiKey: 'not-a-real-key', baseUrl: 'http://127.0.0.1:1', model: 'unavailable' } });
  assert.equal(result.stage, 'confirm'); assert.equal(result.immediate, false); assert.equal(result.reviewUnavailable, true);
  const unknown = await assessSafety({ message: '今天还好。', config: { apiKey: 'not-a-real-key', baseUrl: 'http://127.0.0.1:1', model: 'unavailable' } });
  assert.equal(unknown.reviewUnavailable, true);
});

test('persisted/public metadata excludes private evidence and model reasoning', () => {
  const result = publicSafety({ ...localSafety('我不想活了。'), reasoning: 'INTERNAL_TEST', evidence: [{ turn: 0, quote: 'PRIVATE_EVIDENCE_TEST' }] });
  assert.ok(!JSON.stringify(result).includes('TEST')); assert.equal(result.stage, 'confirm');
});
