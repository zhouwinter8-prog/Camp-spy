import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
const base = 'http://127.0.0.1:8790'; const conversation = 'music-check-' + randomUUID();
const json = async (path, method = 'GET', input) => {
  const r = await fetch(base + path, { method, headers: { 'Content-Type': 'application/json' }, ...(input ? { body: JSON.stringify(input) } : {}) }); assert.ok(r.ok); return r.json();
};
async function turn(message) {
  const r = await fetch(base + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation, message, mode: 'listen' }), signal: AbortSignal.timeout(120000) });
  assert.ok(r.ok); const raw = await r.text();
  const events = raw.split('\n\n').filter(Boolean).map(block => ({ type: block.split('\n')[0].slice(7), value: JSON.parse(block.split('\ndata: ')[1]) }));
  assert.ok(events.some(e => e.type === 'done'), raw); return events;
}
try {
  const catalog = await json('/api/music'); assert.equal(catalog.tracks.length, 2);
  for (const track of catalog.tracks) {
    const r = await fetch(base + track.url, { headers: { Range: 'bytes=0-31' } }); assert.equal(r.status, 206); assert.equal((await r.arrayBuffer()).byteLength, 32);
    const suffix = await fetch(base + track.url, { headers: { Range: 'bytes=-16' } }); assert.equal(suffix.status, 206); assert.equal((await suffix.arrayBuffer()).byteLength, 16);
    const invalid = await fetch(base + track.url, { headers: { Range: 'bytes=999999999-' } }); assert.equal(invalid.status, 416);
  }
  const events = await turn('给我推荐一点真实雨声，我想安静听一会儿。');
  const music = events.find(e => e.type === 'music').value; assert.equal(music.tracks[0].id, 'rain');
  const history = await json('/api/history', 'POST', { conversation }); assert.equal(history.at(-1).music[0].id, 'rain');
  const stopped = await turn('停止播放'); assert.equal(stopped.find(e => e.type === 'music').value.action, 'stop');
  assert.ok(stopped.findIndex(e => e.type === 'music') < stopped.findIndex(e => e.type === 'delta'));
  console.log(JSON.stringify({ audioRange: 'PASS', suffixRange: 'PASS', invalidRange: 'PASS', recommendation: 'PASS', history: 'PASS', immediateStop: 'PASS', answer: events.filter(e => e.type === 'delta').map(e => e.value.text).join('') }, null, 2));
} finally { await json('/api/history', 'DELETE', { conversation }); }
