// Verifies current settings without changing user configuration. One paid model call.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
const base = 'http://127.0.0.1:8790';
const conversation = 'settings-check-' + randomUUID();
async function api(path, method = 'GET', data) {
  const r = await fetch(base + path, { method, headers: { 'Content-Type': 'application/json' }, ...(data ? { body: JSON.stringify(data) } : {}) });
  const value = await r.json(); assert.ok(r.ok, JSON.stringify(value)); return value;
}
try {
  const before = await api('/api/settings'); assert.equal(before.modules.length, 11);
  assert.equal(before.personalities.length, 5); assert.equal(before.chatStyles.length, 4);
  const invalid = structuredClone(before.settings); invalid.modules.social = true;
  const rejected = await fetch(base + '/api/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(invalid) });
  assert.equal(rejected.status, 400); assert.deepEqual((await api('/api/settings')).settings, before.settings);
  assert.ok(!JSON.stringify(before).includes(process.env.DEEPSEEK_API_KEY || '__no_key__'));
  const r = await fetch(base + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation, message: '你叫什么名字？请只回答你的名字。' }), signal: AbortSignal.timeout(95000) });
  const stream = await r.text(); assert.ok(stream.includes('event: done'), stream);
  const history = await api('/api/history', 'POST', { conversation }); assert.ok(history.at(-1).content.includes(before.settings.companion.name));
  console.log(JSON.stringify({ moduleCatalog: '11 modules', personalities: 5, chatStyles: 4, plannedModuleRejected: 'PASS', currentSettingsPreserved: 'PASS', configuredNameInRealReply: 'PASS', secretNotExposed: 'PASS' }));
} finally { await api('/api/history', 'DELETE', { conversation }); }
