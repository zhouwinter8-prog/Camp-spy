import { micError } from './voice-input.js';

export const voiceStyles = {
  soft: { label: '软萌', rate: 0.93, pitch: 1.2 },
  bright: { label: '元气', rate: 1.06, pitch: 1.3 },
  gentle: { label: '温柔', rate: 0.88, pitch: 1.05 }
};
export const voiceGenders = ['auto', 'female', 'male'];
const voiceGenderHints = { female: /女|female|woman|zira|huihui|xiaoxiao|xiaoyi|xiaohan|xiaomeng|xiaomo|xiaorui|yaoyao|晓晓|晓伊|晓涵|晓梦|晓墨|晓睿|慧慧|遥遥/i, male: /男|male|man|david|mark|yunxi|yunyang|yunjian|yunfeng|kangkang|云希|云扬|云健|云枫|康康/i };
export function localChineseVoice(voices) {
  return voices.filter(v => v.localService && /^zh(?:[-_]|$)/i.test(v.lang)).sort((a, b) => Number(/huihui|xiaoxiao|晓晓|慧慧/i.test(b.name)) - Number(/huihui|xiaoxiao|晓晓|慧慧/i.test(a.name)))[0] || null;
}
export function localChineseVoiceForGender(voices, gender = 'auto') { const chinese = voices.filter(v => v.localService && /^zh(?:[-_]|$)/i.test(v.lang)); if (gender === 'female') return chinese.find(v => voiceGenderHints.female.test(v.name)) || null; return localChineseVoice(chinese); }
export class TurnGate {
  constructor({ threshold = 0.014, silenceMs = 1000, minSpeechMs = 240, maxMs = 22000 } = {}) { Object.assign(this, { threshold, silenceMs, minSpeechMs, maxMs }); this.reset(0); }
  reset(now) { this.started = now; this.lastVoice = now; this.voicedMs = 0; this.previous = now; this.hasSpeech = false; }
  update(rms, now) {
    const step = Math.min(150, Math.max(0, now - this.previous)); this.previous = now;
    if (rms >= this.threshold) { this.voicedMs += step; this.lastVoice = now; }
    this.hasSpeech = this.voicedMs >= this.minSpeechMs;
    if (now - this.started >= this.maxMs) return this.hasSpeech ? 'submit' : 'reset';
    if (this.hasSpeech && now - this.lastVoice >= this.silenceMs) return 'submit';
    if (!this.hasSpeech && now - this.started > 6000) return 'reset';
    return 'listen';
  }
}
export function speechChunks(text) {
  return (text.replace(/https?:\/\/\S+/g, '').replace(/[*#_`]/g, '').match(/[^。！？!?\n]{1,110}[。！？!?]?/g) || []).map(s => s.trim()).filter(Boolean);
}

export function initVoiceCall({ onTurn, onActive, onExpression, onStop, beforeStart }) {
  const $ = id => document.getElementById(id);
  const start = $('call-start'), end = $('call-end'), mute = $('call-mute'), interrupt = $('call-interrupt'), finish = $('call-finish'), status = $('call-status'), clock = $('call-time'), panel = $('call-panel'), style = $('call-style'), gender = $('call-gender'), preview = $('call-preview');
  const synth = globalThis.speechSynthesis;
  const supported = !!navigator.mediaDevices?.getUserMedia && !!globalThis.MediaRecorder && !!globalThis.AudioContext;
  let voice = null, active = false, muted = false, phase = 'idle', token = 0, stream, context, source, analyser, recorder, chunks = [], sampleTimer, elapsedTimer, pending, currentUtterance, playbackEnd, disabled = false, busy = false, connectedAt = 0, speakingTimer, previewing = false, refreshTimer, destroyed = false;
  let gate = new TurnGate();
  style.value = Object.hasOwn(voiceStyles, localStorage.getItem('companion-call-style')) ? localStorage.getItem('companion-call-style') : 'soft'; if (gender) gender.value = ['auto', 'female', 'male'].includes(localStorage.getItem('companion-call-gender')) ? localStorage.getItem('companion-call-gender') : 'auto';
  const sayStatus = text => { status.textContent = text; };
  function render() {
    if (destroyed) return;
    start.disabled = active || disabled || busy || !supported || !voice;
    end.hidden = !active; mute.hidden = !active; interrupt.hidden = !active; finish.hidden = !active;
    mute.textContent = muted ? '恢复麦克风' : '静音'; mute.setAttribute('aria-pressed', String(muted));
    finish.disabled = phase !== 'listening' || muted;
    interrupt.disabled = !['speaking', 'replying', 'transcribing'].includes(phase);
    preview.disabled = active || disabled || busy || !voice || previewing; style.disabled = active; if (gender) gender.disabled = active || previewing;
    panel.dataset.active = String(active); panel.dataset.phase = phase;
  }
  function refreshVoices() {
    if (destroyed) return;
    voice = synth ? localChineseVoiceForGender(synth.getVoices(), gender?.value || 'auto') : null;
    $('call-voice').textContent = voice ? `${voice.name} · 本机中文音色` : '本机中文音色加载中；若持续不可用，请用支持系统语音的浏览器。';
    render();
  }
  function stopSpeech() {
    clearTimeout(speakingTimer); synth?.cancel(); currentUtterance = null;
    if (playbackEnd) { const resolve = playbackEnd; playbackEnd = null; resolve(false); }
    previewing = false;
  }
  function discardRecorder() {
    clearInterval(sampleTimer); sampleTimer = null;
    if (recorder && recorder.state !== 'inactive') { recorder.onstop = null; recorder.ondataavailable = null; recorder.stop(); }
    recorder = null; chunks = [];
  }
  function setPhase(value, text) { phase = value; if (text) sayStatus(text); onExpression?.(value === 'listening' ? 'listening' : value === 'speaking' ? 'gentle' : 'thinking'); render(); }
  async function speak(text, session) {
    if (!voice || !synth) throw new Error('本机中文音色不可用');
    stopSpeech();
    for (const sentence of speechChunks(text)) {
      if (session !== token) return false;
      const success = await new Promise(resolve => {
        playbackEnd = resolve;
        const u = new SpeechSynthesisUtterance(sentence); currentUtterance = u;
        const chosen = voiceStyles[style.value] || voiceStyles.soft;
        u.voice = voice; u.lang = voice.lang; u.rate = chosen.rate; u.pitch = chosen.pitch; u.volume = 0.8;
        let settled = false; let localTimer;
        const settle = value => { if (settled) return; settled = true; clearTimeout(localTimer); if (playbackEnd === resolve) playbackEnd = null; resolve(value); };
        u.onend = () => settle(true); u.onerror = () => settle(false);
        speakingTimer = localTimer = setTimeout(() => settle(false), 35000);
        synth.speak(u);
      });
      if (!success) return false;
    }
    return true;
  }
  function hangup(message = '通话已结束，麦克风与播报已停止。') {
    token++; active = false; muted = false; phase = 'idle'; pending?.abort(); pending = null; discardRecorder(); stopSpeech();
    clearInterval(elapsedTimer); elapsedTimer = null;
    stream?.getTracks().forEach(t => t.stop()); stream = null;
    source?.disconnect(); source = null; analyser = null;
    context?.close().catch(() => {}); context = null;
    onStop?.(); onActive?.(false); onExpression?.('idle'); sayStatus(message); render();
  }
  async function handleTurn(blob, session) {
    if (!active || session !== token) return;
    if (blob.size < 100 || blob.size > 8 * 1024 * 1024) { hangup('本轮音频大小无效，请重新接通。'); return; }
    setPhase('transcribing', '正在本机识别…'); pending = new AbortController();
    try {
      const r = await fetch('/api/voice/transcribe', { method: 'POST', headers: { 'Content-Type': blob.type || 'audio/webm' }, body: blob, signal: pending.signal });
      const result = await r.json(); if (session !== token || !active) return;
      if (!r.ok) throw new Error(result.error || '语音识别失败');
      pending = null;
      if (!result.text?.trim()) { sayStatus('没有听清，我继续听。'); arm(session); return; }
      const text = result.text.trim().slice(0, 4000); $('call-caption').textContent = '你：' + text;
      setPhase('replying', '小伴正在回应…');
      const answer = await onTurn(text);
      if (session !== token || !active) return;
      if (!answer?.ok || !answer.text?.trim()) throw new Error('本轮回复未完成，请重新接通或使用文字聊天。');
      $('call-caption').textContent = '小伴：' + answer.text;
      setPhase('speaking', '小伴正在说话 · 可点“打断，我来说”');
      const spoken = await speak(answer.text, session);
      if (session !== token || !active) return;
      if (!spoken) throw new Error('语音播放未完成，回复已保留为文字。可重新接通。');
      arm(session);
    } catch(error) { if (session === token && active && error.name !== 'AbortError') hangup(error.message); }
  }
  function stopTurn(submit, session) {
    if (!recorder || recorder.state !== 'recording') return;
    clearInterval(sampleTimer); sampleTimer = null; const instance = recorder; recorder = null;
    instance.onstop = () => {
      if (!active || session !== token) return;
      const blob = new Blob(chunks, { type: instance.mimeType || 'audio/webm' }); chunks = [];
      if (submit) handleTurn(blob, session); else arm(session);
    };
    instance.stop();
  }
  function arm(session) {
    if (!active || session !== token || !stream) return;
    discardRecorder();
    if (muted) { setPhase('muted', '麦克风已静音'); return; }
    const type = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'].find(t => MediaRecorder.isTypeSupported(t));
    const instance = new MediaRecorder(stream, type ? { mimeType: type } : undefined); recorder = instance; chunks = []; let bytes = 0;
    instance.ondataavailable = e => { if (session === token && e.data.size) { chunks.push(e.data); bytes += e.data.size; if (bytes > 8 * 1024 * 1024) hangup('音频达到大小上限，通话已结束。'); } };
    instance.onerror = () => { if (session === token) hangup('麦克风录音中断，请重新接通。'); };
    gate.reset(performance.now()); instance.start(200); setPhase('listening', '我在听 · 说完停顿约一秒会自动提交');
    const samples = new Float32Array(analyser.fftSize);
    sampleTimer = setInterval(() => {
      if (!active || session !== token || recorder !== instance) return;
      analyser.getFloatTimeDomainData(samples); const rms = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length);
      const action = gate.update(rms, performance.now());
      if (action === 'submit') stopTurn(true, session); else if (action === 'reset') stopTurn(false, session);
    }, 80);
  }
  async function connect() {
    if (active || disabled || busy || !voice || !supported) return;
    const session = ++token; active = true; muted = false; connectedAt = Date.now(); beforeStart?.(); onActive?.(true); setPhase('permission', '请允许麦克风。通话中识别后的话会自动发送至模型。');
    elapsedTimer = setInterval(() => { const seconds = Math.floor((Date.now() - connectedAt) / 1000); clock.textContent = `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`; }, 1000);
    try {
      const response = await fetch('/api/voice/status'); const state = await response.json();
      if (session !== token) return;
      if (!state.ready) throw new Error(state.error || '本地语音模型尚未就绪，请稍后接通。');
      const audio = new AudioContext(); context = audio; await audio.resume();
      const captured = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
      if (session !== token || !active) { captured.getTracks().forEach(t => t.stop()); return; }
      stream = captured; stream.getAudioTracks().forEach(t => t.enabled = !muted); source = context.createMediaStreamSource(stream); analyser = context.createAnalyser(); analyser.fftSize = 1024; source.connect(analyser);
      stream.getAudioTracks().forEach(track => track.onended = () => { if (active) hangup('麦克风连接已断开，通话结束。'); });
      setPhase('speaking', '小伴正在接听…');
      const ready = await speak('喂，我在呢。想说什么，我听着。', session);
      if (!active || session !== token) return;
      if (!ready) throw new Error('本机语音播放失败，请先试听音色。');
      arm(session);
    } catch(error) { if (session === token) hangup(error.name?.endsWith('Error') && ['NotAllowedError', 'NotFoundError', 'NotReadableError', 'SecurityError'].includes(error.name) ? micError(error) : error.message); }
  }
  start.onclick = connect; end.onclick = () => hangup();
  mute.onclick = () => { muted = !muted; if (stream) stream.getAudioTracks().forEach(t => t.enabled = !muted); if (muted && phase === 'listening') { discardRecorder(); setPhase('muted', '麦克风已静音'); } else if (phase === 'muted') arm(token); render(); };
  interrupt.onclick = async () => {
    const wasTranscribing = phase === 'transcribing'; const session = ++token;
    pending?.abort(); pending = null; discardRecorder(); stopSpeech(); onStop?.(); setPhase('waiting', '正在打断上一轮…');
    const deadline = Date.now() + 25000;
    while (active && session === token) {
      if (Date.now() > deadline) { hangup('上一轮尚未结束，请稍后重新接通。'); return; }
      if (!busy) {
        if (wasTranscribing) {
          try { const r = await fetch('/api/voice/status'); const state = await r.json(); if (!state.ready) { await new Promise(resolve => setTimeout(resolve, 500)); continue; } }
          catch { hangup('本地语音服务暂不可用，请稍后重新接通。'); return; }
        }
        arm(session); return;
      }
      await new Promise(resolve => setTimeout(resolve, 100));
    }
  };
  finish.onclick = () => stopTurn(true, token);
  style.onchange = () => { localStorage.setItem('companion-call-style', style.value); }; if (gender) gender.onchange = () => { localStorage.setItem('companion-call-gender', gender.value); refreshVoices(); };
  preview.onclick = async () => { if (previewing) { stopSpeech(); render(); return; } previewing = true; sayStatus('正在试听 ' + voiceStyles[style.value].label + '…'); const session = token; const playback = speak('你好呀，我是小伴。今天想和我说点什么？', session); previewing = true; render(); const ok = await playback.catch(() => false); if (session === token && !active) sayStatus(ok ? '试听结束，喜欢的话就接通吧。' : '试听没有成功，请检查系统声音或换用支持本机语音的浏览器。'); previewing = false; render(); };
  document.querySelectorAll('[data-view]').forEach(b => b.addEventListener('click', () => { if (b.dataset.view !== 'chat' && active) hangup('已离开聊天页，通话结束。'); }));
  document.addEventListener('visibilitychange', () => { if (document.hidden && active) hangup('页面转入后台，通话已结束。需要时可重新接通。'); });
  function destroy() { if (active || previewing) hangup(); destroyed = true; clearTimeout(refreshTimer); synth?.removeEventListener?.('voiceschanged', refreshVoices); }
  window.addEventListener('pagehide', destroy);
  synth?.addEventListener('voiceschanged', refreshVoices); refreshVoices(); refreshTimer = setTimeout(refreshVoices, 1500);
  sayStatus(supported ? '接通后自动收音并发送识别文字 · 录音不保存' : '此浏览器不支持麦克风通话，请用支持录音的浏览器。');
  return { active: () => active, hangup, destroy, setBusy(value) { busy = value; render(); }, setDisabled(value) { disabled = value; render(); } };
}
