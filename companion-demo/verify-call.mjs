// Real local ASR + configured model API; uses a synthetic fixture, never a microphone.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { randomUUID } from 'node:crypto';
const base = 'http://127.0.0.1:8790'; const conversation = 'call-check-' + randomUUID();
try {
  const ready = await (await fetch(base + '/api/voice/status')).json(); assert.equal(ready.ready, true);
  const audio = readFileSync(new URL('./data/voice-smoke.wav', import.meta.url));
  const response = await fetch(base + '/api/voice/transcribe', { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: audio, signal: AbortSignal.timeout(120000) });
  const transcript = await response.json(); assert.ok(response.ok); assert.ok(/你好|聊天|陽光|阳光/.test(transcript.text));
  const chat = await fetch(base + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation, message: transcript.text, mode: 'quiet', channel: 'voice-call', activity: 'companion' }), signal: AbortSignal.timeout(120000) });
  assert.ok(chat.ok); const raw = await chat.text();
  const events = raw.split('\n\n').filter(Boolean).map(block => ({ type: block.split('\n')[0].slice(7), value: JSON.parse(block.split('\ndata: ')[1]) }));
  assert.ok(events.some(e => e.type === 'done'), raw); assert.ok(events.some(e => e.type === 'safety'));
  const answer = events.filter(e => e.type === 'delta').map(e => e.value.text).join(''); assert.ok(/[\u4e00-\u9fff]/.test(answer)); assert.ok(!answer.includes('[['));
  console.log(JSON.stringify({ syntheticAudio: 'PASS', localTranscription: transcript.text, safetyPipeline: 'PASS', modelReply: answer, microphoneCaptured: false, ttsVerification: 'browser audition and lifecycle test separately' }, null, 2));
} finally {
  await fetch(base + '/api/history', { method: 'DELETE', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation }) });
}
