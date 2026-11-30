import test from 'node:test';
import assert from 'node:assert/strict';
import { warmStylePrompt } from './warm-style.mjs';
test('warm overlay respects opt-out, quiet, touch and other activities', () => {
  assert.ok(warmStylePrompt().length > 0);
  for (const options of [{ enabled: false }, { mode: 'quiet' }, { touch: true }, { activity: 'learning' }, { activity: 'creative' }]) assert.equal(warmStylePrompt(options), '');
});
