// Uses synthetic Chinese speech generated with Windows SAPI, not a user recording.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
const base = 'http://127.0.0.1:8790';
let state;
for (let i = 0; i < 30; i++) {
  state = await (await fetch(base + '/api/voice/status')).json();
  if (state.ready) break;
  if (state.error) throw new Error(state.error);
  await new Promise(resolve => setTimeout(resolve, 1000));
}
assert.ok(state.ready, JSON.stringify(state));
const audio = await readFile(new URL('./data/voice-smoke.wav', import.meta.url));
const response = await fetch(base + '/api/voice/transcribe', { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: audio, signal: AbortSignal.timeout(125000) });
const result = await response.json(); assert.ok(response.ok, JSON.stringify(result));
assert.ok(result.local); assert.ok(/[\u4e00-\u9fff]/.test(result.text)); assert.ok(/阳光|聊天/.test(result.text));
function wav(seconds) {
  const bytes = Buffer.alloc(44 + seconds * 32000);
  bytes.write('RIFF'); bytes.writeUInt32LE(bytes.length - 8, 4); bytes.write('WAVEfmt ', 8); bytes.writeUInt32LE(16, 16); bytes.writeUInt16LE(1, 20); bytes.writeUInt16LE(1, 22); bytes.writeUInt32LE(16000, 24); bytes.writeUInt32LE(32000, 28); bytes.writeUInt16LE(2, 32); bytes.writeUInt16LE(16, 34); bytes.write('data', 36); bytes.writeUInt32LE(bytes.length - 44, 40); return bytes;
}
const silence = await fetch(base + '/api/voice/transcribe', { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: wav(1) });
assert.equal(silence.status, 200); assert.equal((await silence.json()).text, '');
const invalid = await fetch(base + '/api/voice/transcribe', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); assert.equal(invalid.status, 415);
const excessive = await fetch(base + '/api/voice/transcribe', { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: wav(66) }); assert.equal(excessive.status, 400);
const broken = await fetch(base + '/api/voice/transcribe', { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: Buffer.alloc(400, 5) }); assert.equal(broken.status, 400);
console.log(JSON.stringify({ localModel: state.model, syntheticChineseTranscript: result.text, seconds: result.duration, silence: 'PASS', invalidMedia: 'PASS', durationLimit: 'PASS', brokenAudio: 'PASS' }, null, 2));
