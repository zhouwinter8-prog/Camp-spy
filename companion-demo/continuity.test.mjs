import test from 'node:test';
import assert from 'node:assert/strict';
import { dialogueContext } from './continuity.mjs';
const pair = (user, assistant = '收到。') => [{ role: 'user', content: user }, { role: 'assistant', content: assistant }];
test('old user facts survive a short recent window without copying assistant guesses', () => {
  const rows = [...pair('叫我阿禾，我不喜欢反复追问。', 'ASSISTANT_GUESS'), ...Array.from({ length: 20 }, (_, i) => pair(`今天第${i}条小事。`)).flat(), ...pair('更正一下，叫我小禾。')];
  const result = dialogueContext(rows, { historyMessages: 6, current: '你还记得我的称呼吗' });
  assert.equal(result.messages.length, 6); assert.equal(result.messages[0].role, 'user');
  assert.ok(result.quotes.some(q => q.text.includes('阿禾')));
  assert.ok(result.messages.some(q => q.content.includes('小禾')));
  assert.ok(!result.prompt.includes('ASSISTANT_GUESS'));
  assert.ok(result.prompt.includes('更正为准'));
});
test('context is bounded, respects opt-out and never splits a message pair', () => {
  const rows = Array.from({ length: 20 }, () => pair('不要' + '长'.repeat(800), '回复'.repeat(100))).flat();
  const result = dialogueContext(rows, { historyMessages: 40, maxChars: 2500 });
  assert.equal(result.messages.length % 2, 0); assert.ok(result.messages.reduce((n, m) => n + m.content.length, 0) <= 2500);
  assert.ok(result.quotes.reduce((n, q) => n + q.text.length, 0) <= 2400);
  assert.equal(dialogueContext(rows, { enabled: false }).prompt, '');
  assert.deepEqual(dialogueContext([]).messages, []);
});
