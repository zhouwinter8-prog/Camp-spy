import test from 'node:test';
import assert from 'node:assert/strict';
import { isAllowedPipecatOrigin, resolvePipecatPython } from './pipecat-live.mjs';

test('Pipecat prefers the bundled ABI-matched Python unless explicitly configured', () => {
  const bundled = 'C:/demo/vendor/chattts-runtime/Scripts/python.exe';
  assert.equal(resolvePipecatPython({ configured: 'C:/custom/python.exe', bundled, exists: () => true }), 'C:/custom/python.exe');
  assert.equal(resolvePipecatPython({ configured: '', bundled, exists: path => path === bundled }), bundled);
  assert.equal(resolvePipecatPython({ configured: '', bundled, exists: () => false, fallback: 'python3' }), 'python3');
});

test('Pipecat WebSocket allows the local Bramble web app and rejects unrelated origins', () => {
  for (const origin of ['http://localhost:3015', 'http://127.0.0.1:3015', 'http://localhost:8081', 'http://127.0.0.1:8081']) {
    assert.equal(isAllowedPipecatOrigin(origin, 8790), true, origin);
  }
  assert.equal(isAllowedPipecatOrigin('http://localhost:8790', 8790), true);
  assert.equal(isAllowedPipecatOrigin('https://attacker.example', 8790), false);
  assert.equal(isAllowedPipecatOrigin('http://localhost:3016', 8790), false);
  assert.equal(isAllowedPipecatOrigin(undefined, 8790), true, 'native WebSocket clients may omit Origin');
});
