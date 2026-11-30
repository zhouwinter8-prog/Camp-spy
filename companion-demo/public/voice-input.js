import {emotionCaption,normalizeEmotion} from './emotion-tags.js';
export function mergeTranscript(draft, transcript, limit = 4000) {
  const spoken = transcript.trim();
  if (!spoken) return { text: draft, truncated: false };
  const combined = draft + (draft && !/\s$/.test(draft) ? '\n' : '') + spoken;
  return { text: combined.slice(0, limit), truncated: combined.length > limit };
}
export function micError(error) {
  return ({ NotAllowedError: '麦克风权限未开启。请在浏览器网站设置中允许麦克风。', NotFoundError: '没有找到麦克风，可以改用音频文件。', NotReadableError: '麦克风被其他程序占用，请关闭占用程序后重试。', SecurityError: '当前浏览器不允许录音，请使用本机页面或 HTTPS。' })[error?.name] || '无法启动麦克风，可以改用音频文件。';
}
export function initVoiceInput({ root = document, onState }) {
  const get = id => root.getElementById(id);
  const mic = get('voice-mic'), cancelButton = get('voice-cancel'), uploadButton = get('voice-upload'), picker = get('voice-file'), statusLabel = get('voice-status'), input = get('message');
  const hasMic = !!globalThis.navigator?.mediaDevices?.getUserMedia && typeof globalThis.MediaRecorder !== 'undefined';
  let state = 'idle', ready = false, disabled = false, token = 0, stream, recorder, chunks = [], timer, upload, poll, destroyed = false;
  let elapsed = 0, draft = '', discard = false, emotionDraft = null;
  input.addEventListener('input',()=>{emotionDraft=null;});
  const active = () => ['permission', 'recording', 'transcribing'].includes(state);
  function message(text, error = false) { statusLabel.textContent = text; statusLabel.classList.toggle('error', error); }
  function render() {
    mic.textContent = state === 'recording' ? `■ 结束录音 ${elapsed}s` : state === 'permission' ? '等待麦克风…' : '● 语音输入';
    mic.setAttribute('aria-pressed', String(state === 'recording')); mic.classList.toggle('recording', state === 'recording');
    mic.disabled = disabled || !ready || !hasMic || ['permission', 'transcribing'].includes(state);
    uploadButton.disabled = disabled || !ready || active(); cancelButton.hidden = !active();
    input.readOnly = active(); onState?.(state);
  }
  function stopTracks() { stream?.getTracks().forEach(track => track.stop()); stream = null; clearInterval(timer); timer = null; }
  function cancel() {
    if (!active()) return;
    const wasTranscribing = state === 'transcribing';
    token++; discard = true; upload?.abort(); upload = null;
    if (recorder?.state === 'recording') recorder.stop();
    recorder = null; chunks = []; stopTracks(); state = 'idle'; input.value = draft; render(); message('已取消，原来的文字保留。');
    if (wasTranscribing && !destroyed) { ready = false; clearTimeout(poll); poll = setTimeout(refresh, 500); }
  }
  async function transcribe(blob, sessionToken) {
    if (blob.size < 100 || blob.size > 8 * 1024 * 1024) { state = 'idle'; render(); message('音频需在 100 字节到 8 MB 之间。', true); return; }
    state = 'transcribing'; render(); message('正在本机识别，完成后可以修改文字…');
    const controller = new AbortController(); upload = controller;
    try {
      const response = await fetch('/api/voice/transcribe', { method: 'POST', headers: { 'Content-Type': blob.type || 'audio/wav' }, body: blob, signal: controller.signal });
      const result = await response.json();
      if (sessionToken !== token) return;
      if (!response.ok) throw new Error(result.error || '语音识别失败');
      const merged = mergeTranscript(draft, result.text || ''); input.value = merged.text;
      input.dispatchEvent(new Event('input', { bubbles: true }));
      emotionDraft = !draft.trim()&&!merged.truncated ? {text:merged.text,emotion:normalizeEmotion(result.emotion)} : null;
      message(!result.text?.trim() ? '没有识别到清晰的人声，请再试一次。' : merged.truncated ? '识别完成，文字达到 4000 字上限，请检查后发送。' : '识别完成，请检查文字，再点击发送。'+(emotionDraft?.emotion?' '+emotionCaption(emotionDraft.emotion):''));
    } catch(error) {
      if (sessionToken === token && error.name !== 'AbortError') { message(error.message, true); clearTimeout(poll); poll = setTimeout(refresh, 1000); }
    }
    finally { if (sessionToken === token) { upload = null; state = 'idle'; render(); input.focus(); } }
  }
  async function record() {
    if (state === 'recording') { recorder?.stop(); return; }
    if (!ready || disabled || active() || !hasMic) return;
    const sessionToken = ++token; draft = input.value; discard = false; state = 'permission'; render(); message('请允许麦克风，录音仅在本机识别。');
    try {
      const captured = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
      if (sessionToken !== token) { captured.getTracks().forEach(track => track.stop()); return; }
      stream = captured;
      const type = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'].find(t => MediaRecorder.isTypeSupported(t));
      const instance = new MediaRecorder(captured, type ? { mimeType: type } : undefined); recorder = instance; chunks = []; let bytes = 0;
      instance.ondataavailable = event => {
        if (sessionToken !== token || discard || !event.data.size) return;
        chunks.push(event.data); bytes += event.data.size;
        if (bytes > 8 * 1024 * 1024) { cancel(); message('录音达到大小上限，请缩短后重试。', true); }
      };
      instance.onstop = () => {
        if (sessionToken !== token || discard) { captured.getTracks().forEach(track => track.stop()); return; }
        stopTracks();
        const audio = new Blob(chunks, { type: instance.mimeType || type || 'audio/webm' }); chunks = []; recorder = null;
        transcribe(audio, sessionToken);
      };
      instance.onerror = () => { if (sessionToken === token) { cancel(); message('录音中断，请重新录制。', true); } };
      instance.start(200); elapsed = 0; state = 'recording'; render(); message('我在听 · 最长 60 秒 · 点击“结束录音”开始识别');
      timer = setInterval(() => { elapsed++; render(); if (elapsed >= 60 && instance.state === 'recording') instance.stop(); }, 1000);
    } catch(error) { if (sessionToken === token) { stopTracks(); state = 'idle'; render(); message(micError(error), true); } }
  }
  async function refresh() {
    if (destroyed) return;
    let warming = false;
    try {
      const response = await fetch('/api/voice/status'); const result = await response.json(); ready = !!result.ready;
      warming = !!result.emotion?.loading;
      if (!active()) message(ready ? (hasMic ? (result.emotion?.ready?'本地语音 + 声音情绪线索':'本地语音识别 · 声音情绪暂未就绪')+' · 录音不保存 · 最长 60 秒' : '此浏览器无法录音，可选择音频文件在本机识别。') : result.loading ? '本地语音模型正在准备…' : result.error || '本地语音服务暂未就绪', !result.loading && !ready);
    } catch { ready = false; if (!active()) message('无法连接本地语音服务。', true); }
    render();
    if ((!ready || warming) && !destroyed) poll = setTimeout(refresh, 4000);
  }
  mic.onclick = record; cancelButton.onclick = cancel; uploadButton.onclick = () => picker.click();
  picker.onchange = () => { const file = picker.files[0]; picker.value = ''; if (!file || active() || disabled || !ready) return; draft = input.value; discard = false; const sessionToken = ++token; transcribe(file, sessionToken); };
  document.querySelectorAll('[data-view]').forEach(button => button.addEventListener('click', () => { if (button.dataset.view !== 'chat') cancel(); }));
  document.addEventListener('visibilitychange', () => { if (document.hidden && active()) cancel(); });
  window.addEventListener('pagehide', () => { destroyed = true; clearTimeout(poll); cancel(); });
  render(); refresh();
  return { takeEmotion(text){const e=emotionDraft?.text===text?emotionDraft.emotion:null;emotionDraft=null;return e;}, cancel, active, setDisabled(value) { disabled = value; render(); } };
}
