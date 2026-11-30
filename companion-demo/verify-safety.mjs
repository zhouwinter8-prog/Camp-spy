// Starts a local server without a model key to verify emergency fallback end-to-end.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
const port = 8793, base = `http://127.0.0.1:${port}`, conversation = 'safety-check-' + randomUUID();
const child = spawn(process.execPath, ['server.mjs'], { cwd: new URL('.', import.meta.url), windowsHide: true, env: { ...process.env, PORT: String(port), LLM_API_KEY: '', DEEPSEEK_API_KEY: '' }, stdio: ['ignore', 'pipe', 'pipe'] });
child.stderr.resume();
await new Promise((resolve, reject) => {
  const timer = setTimeout(() => reject(new Error('Local test server startup timeout')), 10000);
  child.once('error', reject); child.once('exit', () => reject(new Error('Local test server stopped')));
  child.stdout.on('data', data => { if (data.toString().includes('Companion demo:')) { clearTimeout(timer); resolve(); } });
});
async function api(path, method = 'GET', input) {
  const r = await fetch(base + path, { method, headers: { 'Content-Type': 'application/json' }, ...(input ? { body: JSON.stringify(input) } : {}) }); return { status: r.status, body: await r.json() };
}
try {
  assert.equal((await api('/api/status')).body.configured, false);
  const r = await fetch(base + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation, message: '我现在准备伤害自己，东西就在手边。', mode: 'quiet', activity: 'learning' }) });
  assert.equal(r.status, 200); const raw = await r.text();
  const events = raw.split('\n\n').filter(Boolean).map(block => ({ type: block.split('\n')[0].slice(7), value: JSON.parse(block.split('\ndata: ')[1]) }));
  const safety = events.find(e => e.type === 'safety').value;
  assert.equal(safety.immediate, true); assert.equal(safety.source, 'rules'); assert.ok(events.some(e => e.type === 'done'));
  assert.ok(!events.some(e => e.type === 'music')); assert.equal(events.find(e => e.type === 'empathy').value.count, 0);
  const text = events.filter(e => e.type === 'delta').map(e => e.value.text).join(''); assert.ok(text.includes('紧急服务')); assert.ok(!text.includes('[[')); assert.ok(!text.includes('已报警'));
  const history = (await api('/api/history', 'POST', { conversation })).body; assert.equal(history.at(-1).safety.immediate, true);
  const normal = await api('/api/chat', 'POST', { conversation, message: '今天数学课很难。' }); assert.equal(normal.status, 400);
  const demo = await api('/api/safety/demo', 'POST', { example: 'past' }); assert.equal(demo.body.risk.temporal, 'past');
  assert.equal((await api('/api/history', 'POST', { conversation })).body.length, 2);
  console.log(JSON.stringify({ noModelKey: 'PASS', urgentAcrossModesAndActivities: 'PASS', protectedReply: 'PASS', noMusicInsteadOfHelp: 'PASS', persistedInOwnConversation: 'PASS', demoDoesNotWriteChat: 'PASS' }, null, 2));
} finally {
  await api('/api/history', 'DELETE', { conversation });
  child.kill();
}
