import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { randomUUID } from 'node:crypto';

export function validateAudioType(type = '') {
  return /^(audio\/(webm|ogg|wav|x-wav|wave|mpeg|mp4|x-m4a|aac|flac|x-flac)|video\/webm)(;|$)/i.test(type);
}
export function createVoiceService({ python = process.env.VOICE_PYTHON || 'python', worker = fileURLToPath(new URL('./scripts/voice-worker.py', import.meta.url)), startupTimeout = 90000, requestTimeout = 120000, available, modelName='Whisper base · CPU int8' } = {}) {
  let child; let ready = false; let startupError = ''; let buffer = ''; let current; let startupTimer; let disposed = false;
  const installed = available || (() => existsSync(new URL('./vendor/voice/faster_whisper/', import.meta.url)) && existsSync(new URL('./models/whisper-base/model.bin', import.meta.url)));
  function start() {
    if (child || disposed || !installed()) return;
    startupError = ''; buffer = '';
    const process = spawn(python, ['-u', worker], { windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] });
    child = process;
    startupTimer = setTimeout(() => { if (!ready) { startupError = '语音模型加载超时，请重启服务。'; process.kill(); } }, startupTimeout);
    process.stdout.setEncoding('utf8');
    process.stdout.on('data', chunk => {
      buffer += chunk;
      let end;
      while ((end = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, end); buffer = buffer.slice(end + 1);
        let event; try { event = JSON.parse(line); } catch { continue; }
        if (event.event === 'ready') { ready = true; clearTimeout(startupTimer); }
        if (event.event === 'startup-error') { startupError = event.error; clearTimeout(startupTimer); }
        if (current && event.id === current.id) { const task = current; current = null; event.error ? task.reject(new Error(event.error)) : task.resolve(event); }
      }
    });
    process.stderr.on('data', () => {}); // Never echo audio, transcripts, provider keys or request payloads.
    process.stdin.on('error', () => {});
    process.on('error', () => { startupError = '无法启动本地 Python 语音服务。'; });
    process.on('close', () => {
      if (child !== process) return;
      clearTimeout(startupTimer); child = null; ready = false;
      if (current) { const task = current; current = null; task.reject(new Error('语音识别进程已停止，请重试。')); }
    });
  }
  function status() {
    return { ready, installed: installed(), loading: !!child && !ready && !startupError, busy: !!current, local: true, model: modelName, maxSeconds: 60, error: startupError || (!installed() ? '本地语音依赖或模型尚未安装。' : '') };
  }
  function transcribe(audio, signal) {
    if (!ready) return Promise.reject(new Error('语音模型尚未就绪，请稍后重试。'));
    if (current) return Promise.reject(new Error('正在识别上一段语音，请稍后重试。'));
    if (audio.length < 100 || audio.length > 8 * 1024 * 1024) return Promise.reject(new Error('音频大小需在 100 字节到 8 MB 之间。'));
    if (signal?.aborted) return Promise.reject(new Error('已取消语音识别。'));
    return new Promise((resolve, reject) => {
      const id = randomUUID();
      const stop = message => { if (current?.id !== id) return; const task = current; current = null; ready = false; child?.kill(); task.reject(new Error(message)); };
      const timer = setTimeout(() => stop('语音识别超时，请重试。'), requestTimeout);
      const aborted = () => stop('已取消语音识别。');
      signal?.addEventListener('abort', aborted, { once: true });
      const cleanup = () => { clearTimeout(timer); signal?.removeEventListener('abort', aborted); };
      current = { id, resolve: value => { cleanup(); resolve(value); }, reject: error => { cleanup(); reject(error); } };
      child.stdin.write(JSON.stringify({ id, audio: audio.toString('base64') }) + '\n', error => { if (error) stop('无法向本地识别进程发送音频。'); });
    });
  }
  function close() { disposed = true; clearTimeout(startupTimer); child?.kill(); }
  return { start, status, transcribe, close };
}
