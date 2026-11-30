import test from 'node:test';
import assert from 'node:assert/strict';
import { TurnGate, localChineseVoice, localChineseVoiceForGender, voiceStyles, speechChunks, initVoiceCall } from './public/voice-call.js';

test('turn detector ignores silence and short clicks, then submits one spoken segment', () => {
  const gate = new TurnGate(); gate.reset(0);
  for (let t = 80; t <= 1200; t += 80) assert.equal(gate.update(0.001, t), 'listen');
  gate.update(0.05, 1280); gate.update(0.001, 1360); assert.equal(gate.hasSpeech, false);
  for (let t = 1440; t <= 1920; t += 80) gate.update(0.03, t);
  assert.equal(gate.hasSpeech, true); assert.equal(gate.update(0.001, 2400), 'listen'); assert.equal(gate.update(0.001, 3000), 'submit');
  gate.reset(0); assert.equal(gate.update(0, 7000), 'reset');
});
test('cute styles stay bounded and only an explicitly local Chinese voice is selected', () => {
  const remote = { name: 'Remote Chinese', lang: 'zh-CN', localService: false };
  const local = { name: 'Microsoft Huihui', lang: 'zh-CN', localService: true };
  assert.equal(localChineseVoice([remote, { name: 'English', lang: 'en-US', localService: true }]), null);
  assert.equal(localChineseVoice([remote, local]), local);
  const female = { name: 'Microsoft Xiaoxiao Online', lang: 'zh-CN', localService: true }; const male = { name: 'Microsoft Yunxi', lang: 'zh-CN', localService: true };
  assert.equal(localChineseVoiceForGender([remote, female, male], 'female'), female); assert.equal(localChineseVoiceForGender([remote, female, male], 'male'), female); assert.equal(localChineseVoiceForGender([remote, male], 'female'), null);
  for (const preset of Object.values(voiceStyles)) { assert.ok(preset.rate >= .8 && preset.rate <= 1.15); assert.ok(preset.pitch >= 1 && preset.pitch <= 1.35); }
  const chunks = speechChunks('你好。\n' + '很长的回复'.repeat(80) + '！'); assert.ok(chunks.every(c => c.length <= 111)); assert.ok(!speechChunks('看 https://example.com')[0].includes('https'));
});

test('hanging up while permission is pending releases late microphone capture and never submits', async () => {
  const keys = ['document', 'window', 'navigator', 'localStorage', 'speechSynthesis', 'SpeechSynthesisUtterance', 'MediaRecorder', 'AudioContext'];
  const originals = new Map(keys.map(k => [k, Object.getOwnPropertyDescriptor(globalThis, k)]));
  const originalFetch = globalThis.fetch;
  const elements = new Map();
  const node = id => { if (!elements.has(id)) elements.set(id, { value: id === 'call-style' ? 'soft' : '', dataset: {}, textContent: '', setAttribute() {} }); return elements.get(id); };
  let permissionResolve, stopped = 0, closed = 0, turns = 0;
  const capture = new Promise(resolve => permissionResolve = resolve);
  const track = { stop() { stopped++; }, enabled: true };
  const captured = { getTracks: () => [track], getAudioTracks: () => [track] };
  const values = {
    document: { getElementById: node, querySelectorAll: () => [], addEventListener() {} },
    window: { addEventListener() {} }, navigator: { mediaDevices: { getUserMedia: () => capture } },
    localStorage: { getItem: () => null, setItem() {} },
    speechSynthesis: { getVoices: () => [{ name: 'Huihui', lang: 'zh-CN', localService: true }], addEventListener() {}, cancel() {} },
    SpeechSynthesisUtterance: class {}, MediaRecorder: class {},
    AudioContext: class { async resume() {} async close() { closed++; } }
  };
  try {
    for (const [k, value] of Object.entries(values)) Object.defineProperty(globalThis, k, { configurable: true, writable: true, value });
    globalThis.fetch = async () => ({ json: async () => ({ ready: true }) });
    const call = initVoiceCall({ onTurn: () => { turns++; }, onActive() {}, onStop() {} });
    const connection = node('call-start').onclick();
    await new Promise(resolve => setImmediate(resolve)); assert.equal(call.active(), true);
    call.hangup(); permissionResolve(captured); await connection;
    assert.equal(call.active(), false); assert.equal(stopped, 1); assert.equal(closed, 1); assert.equal(turns, 0); call.destroy();
  } finally {
    globalThis.fetch = originalFetch;
    for (const k of keys) { const descriptor = originals.get(k); if (descriptor) Object.defineProperty(globalThis, k, descriptor); else delete globalThis[k]; }
  }
});

test('a recorded turn transcribes, submits once, speaks its reply and rearms until hangup', async () => {
  const keys = ['document', 'window', 'navigator', 'localStorage', 'speechSynthesis', 'SpeechSynthesisUtterance', 'MediaRecorder', 'AudioContext'];
  const originals = new Map(keys.map(k => [k, Object.getOwnPropertyDescriptor(globalThis, k)])); const originalFetch = globalThis.fetch;
  const elements = new Map(); const node = id => { if (!elements.has(id)) elements.set(id, { value: id === 'call-style' ? 'soft' : '', dataset: {}, textContent: '', setAttribute() {} }); return elements.get(id); };
  let stopped = 0, uploads = 0, submissions = 0; const spoken = []; let call;
  const track = { stop() { stopped++; }, enabled: true }; const stream = { getTracks: () => [track], getAudioTracks: () => [track] };
  class Recorder {
    static isTypeSupported() { return true; }
    constructor() { this.mimeType = 'audio/webm'; this.state = 'inactive'; }
    start() { this.state = 'recording'; }
    stop() { this.state = 'inactive'; queueMicrotask(() => { this.ondataavailable?.({ data: new Blob([new Uint8Array(256)]) }); this.onstop?.(); }); }
  }
  const values = {
    document: { getElementById: node, querySelectorAll: () => [], addEventListener() {} }, window: { addEventListener() {} },
    navigator: { mediaDevices: { getUserMedia: async () => stream } }, localStorage: { getItem: () => null, setItem() {} },
    speechSynthesis: { getVoices: () => [{ name: 'Huihui', lang: 'zh-CN', localService: true }], addEventListener() {}, cancel() {}, speak(u) { spoken.push(u.text); queueMicrotask(() => u.onend?.()); } },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } }, MediaRecorder: Recorder,
    AudioContext: class { async resume() {} async close() {} createMediaStreamSource() { return { connect() {}, disconnect() {} }; } createAnalyser() { return { fftSize: 1024, getFloatTimeDomainData(array) { array.fill(0); } }; } }
  };
  try {
    for (const [k, value] of Object.entries(values)) Object.defineProperty(globalThis, k, { configurable: true, writable: true, value });
    globalThis.fetch = async (url, options) => {
      if (url === '/api/voice/status') return { json: async () => ({ ready: true }) };
      assert.equal(url, '/api/voice/transcribe'); assert.equal(options.body.size, 256); uploads++;
      return { ok: true, json: async () => ({ text: '你好，小伴。' }) };
    };
    call = initVoiceCall({ onTurn: async text => { assert.equal(text, '你好，小伴。'); submissions++; return { ok: true, text: '你好，我在听。' }; }, onActive() {}, onStop() {} });
    await node('call-start').onclick(); assert.equal(node('call-panel').dataset.phase, 'listening');
    node('call-finish').onclick();
    for (let i = 0; i < 8; i++) await new Promise(resolve => setImmediate(resolve));
    assert.equal(uploads, 1); assert.equal(submissions, 1); assert.ok(spoken.includes('你好，我在听。')); assert.equal(node('call-panel').dataset.phase, 'listening');
    call.hangup(); assert.equal(stopped, 1); assert.equal(call.active(), false);
  } finally {
    call?.destroy(); globalThis.fetch = originalFetch;
    for (const k of keys) { const descriptor = originals.get(k); if (descriptor) Object.defineProperty(globalThis, k, descriptor); else delete globalThis[k]; }
  }
});
