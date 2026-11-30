import test from 'node:test';
import assert from 'node:assert/strict';
import { appCapabilities, isAllowedNativeOrigin, normalizeApiPath } from './mobile-api.mjs';

test('versioned app routes reuse the existing API handlers without rewriting query strings', () => {
  assert.equal(normalizeApiPath('/api/v1/chat'), '/api/chat');
  assert.equal(normalizeApiPath('/api/v1/memory-agent/search'), '/api/memory-agent/search');
  assert.equal(normalizeApiPath('/api/v1'), '/api');
  assert.equal(normalizeApiPath('/api/v10/chat'), '/api/v10/chat');
  assert.equal(normalizeApiPath('/api/chat'), '/api/chat');
});

test('native WebSocket clients may omit Origin while browser cross-site origins remain blocked', () => {
  const allowed = ['http://127.0.0.1:8790', 'http://localhost:8790', 'http://127.0.0.1:3015', 'http://localhost:3015', 'http://127.0.0.1:8081', 'http://localhost:8081'];
  assert.equal(isAllowedNativeOrigin(undefined, allowed), true);
  assert.equal(isAllowedNativeOrigin(allowed[0], allowed), true);
  assert.equal(isAllowedNativeOrigin('http://localhost:3015', allowed), true);
  assert.equal(isAllowedNativeOrigin('https://attacker.example', allowed), false);
});

test('mobile capability snapshot describes readiness without exposing model credentials', () => {
  const result = appCapabilities({
    model: { configured: true, model: 'deepseek-flash', apiKey: 'must-not-leak' },
    voice: { ready: true, engine: 'Whisper' },
    tts: { ready: false, engine: 'ChatTTS' },
    call: { installed: true, voice: true, active: false, engine: 'Pipecat' },
    memory: { enabled: true, method: 'SQLite FTS5' },
    settings: { modules: { diary: true } }
  });
  assert.deepEqual(result.chat, { available: true, model: 'deepseek-flash' });
  assert.equal(result.speechOutput.available, false);
  assert.deepEqual(result.modules, { diary: true });
  assert.equal(JSON.stringify(result).includes('must-not-leak'), false);
});
