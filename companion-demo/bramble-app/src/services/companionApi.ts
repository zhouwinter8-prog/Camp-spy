import { storage, storageScope } from '@/utils/storage';
import { File, Paths } from 'expo-file-system';
import { createAudioPlayer } from 'expo-audio';
import { Platform } from 'react-native';

const DEFAULT_BASE = 'http://127.0.0.1:8790/api/v1';
const BASE_KEY = 'bb_companion_api_v1';
const CONVERSATION_KEY = 'bb_companion_conversation_v1';

export function apiBaseUrl(): string {
  if (Platform.OS === 'web' && typeof window !== 'undefined' && window.location.protocol === 'https:') return `${window.location.origin}/api/v1`;
  const browserBase = Platform.OS === 'web' && typeof window !== 'undefined' && window.location.port === '3015'
    ? `${window.location.protocol}//${window.location.hostname}:8790/api/v1`
    : '';
  const configured = process.env.EXPO_PUBLIC_COMPANION_API_URL || browserBase || storage.get(BASE_KEY, DEFAULT_BASE);
  return configured.replace(/\/+$/, '');
}

export function saveApiBaseUrl(value: string): void {
  const normalized = value.trim().replace(/\/+$/, '');
  storage.set(BASE_KEY, normalized || DEFAULT_BASE);
}

export interface LiveCallStatus {
  installed: boolean;
  active: boolean;
  engine: string;
  asr?: string;
  voice: boolean;
  local: boolean;
  interruptionProfile?: 'speaker' | 'headphones' | 'manual';
}

export interface TtsStatus { ready: boolean; error?: string; device?: string; }

export async function getLiveCallStatus(): Promise<LiveCallStatus> {
  return (await request('/call/status')).json() as Promise<LiveCallStatus>;
}

export async function getTtsStatus(): Promise<TtsStatus> {
  return (await request('/tts/status')).json() as Promise<TtsStatus>;
}

function callSocketUrl(base: string): string {
  const url = new URL(base);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  url.pathname = `${url.pathname.replace(/\/+$/, '')}/call/live`;
  url.search = '';
  url.hash = '';
  return url.toString();
}

// Connect order for the live-call socket. The Expo web app (port 3015) prefers the
// local bridge on 3016, but the backend now whitelists http://localhost:3015 as a
// WebSocket origin, so the direct socket is kept as a fallback instead of failing
// the whole call when the bridge is not running.
export function liveCallWebSocketUrls(): string[] {
  const direct = callSocketUrl(apiBaseUrl());
  const candidates = [direct];
  if (Platform.OS === 'web' && typeof window !== 'undefined' && window.location.port === '3015' && new URL(direct).port === '8790') {
    const bridged = new URL(direct);
    bridged.hostname = window.location.hostname;
    bridged.port = '3016';
    candidates.unshift(bridged.toString());
  }
  return candidates;
}

export function liveCallWebSocketUrl(): string {
  return liveCallWebSocketUrls()[0];
}

function newConversationId(): string {
  const value = globalThis.crypto?.randomUUID?.();
  return value || 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = Math.random() * 16 | 0;
    return (c === 'x' ? r : (r & 0x3 | 0x8)).toString(16);
  });
}

export function conversationId(): string {
  const existing = storage.get<string>(CONVERSATION_KEY, '');
  if (existing) return existing;
  const created = newConversationId();
  storage.set(CONVERSATION_KEY, created);
  return created;
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    const headers=new Headers(init?.headers);
    if(storageScope())headers.set('X-Trial-User',storageScope());
    response = await fetch(`${apiBaseUrl()}${path}`, {...init,headers});
  } catch {
    throw new Error('连接不到小棘服务。请确认电脑上的 Demo 服务已启动，并检查本地 API 地址。');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { error?: string };
    throw new Error(body.error || `小棘服务暂不可用（${response.status}）`);
  }
  return response;
}

export interface ApiHistoryMessage {
  role: 'user' | 'assistant';
  content: string;
  memorySources?: MemorySource[];
  safety?: { stage?: string };
}

export interface MemorySource {
  id: string;
  quote: string;
  recordedAt: string | null;
  event?: { id: string; title: string; policy: string };
}

export interface ChatDone {
  expression?: string;
  memorySources?: MemorySource[];
  memorySaved?: boolean;
  truncated?: boolean;
}

export interface SafetyAssessment {
  stage?: string;
  temporal?: string;
  immediate?: boolean;
  subject?: string;
}

export async function loadHistory(): Promise<ApiHistoryMessage[]> {
  const response = await request('/history', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ conversation: conversationId() }),
  });
  return response.json() as Promise<ApiHistoryMessage[]>;
}

export async function clearServerHistory(): Promise<void> {
  await request('/history', {
    method: 'DELETE', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ conversation: conversationId() }),
  });
  storage.set(CONVERSATION_KEY, newConversationId());
}

export async function streamChat(
  message: string,
  options: { signal?: AbortSignal; mode?: 'listen' | 'quiet' | 'solve'; channel?: 'voice-call'; callPlayback?: { interrupted: boolean; heard?: string }; onText: (text: string) => void; onExpression?: (expression: string) => void; onSafety?: (risk: SafetyAssessment) => void; onDone?: (done: ChatDone) => void },
): Promise<void> {
  const response = await request('/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ conversation: conversationId(), message, mode: options.mode || 'listen', activity: 'companion', agent: 'companion', ...(options.channel ? { channel: options.channel } : {}), ...(options.callPlayback ? { callPlayback: options.callPlayback } : {}) }),
    signal: options.signal,
  });
  const contentType = response.headers.get('content-type') || '';
  if (!contentType.includes('text/event-stream')) {
    const payload = await response.json().catch(() => ({})) as { error?: string };
    throw new Error(payload.error || '小棘没有返回可读的回复');
  }

  const decoder = new TextDecoder();
  let buffer = '';
  let currentEvent = 'message';
  let data: string[] = [];
  let sawDone = false;
  let sawError: string | null = null;
  const dispatch = () => {
    if (!data.length) { currentEvent = 'message'; return; }
    const raw = data.join('\n');
    data = [];
    try {
      const event = JSON.parse(raw) as Record<string, unknown>;
      if (currentEvent === 'delta' && typeof event.text === 'string') options.onText(event.text);
      if (currentEvent === 'expression' && typeof event.expression === 'string') options.onExpression?.(event.expression);
      if (currentEvent === 'safety') options.onSafety?.(event as SafetyAssessment);
      if (currentEvent === 'done') { sawDone = true; options.onDone?.(event as ChatDone); }
      if (currentEvent === 'error') { sawError = typeof event.error === 'string' ? event.error : '回复失败'; }
    } catch (error) {
      if (error instanceof Error && !/JSON|Unexpected token|position/i.test(error.message)) throw error;
      throw new Error('无法解析小棘的流式回复');
    } finally {
      currentEvent = 'message';
    }
  };
  const consume = (chunk: string, flush = false) => {
    buffer += chunk;
    let boundary: number;
    while ((boundary = buffer.search(/\r?\n\r?\n/)) >= 0) {
      const block = buffer.slice(0, boundary);
      const sep = buffer.slice(boundary).match(/^\r?\n\r?\n/)?.[0] || '\n\n';
      buffer = buffer.slice(boundary + sep.length);
      for (const line of block.split(/\r?\n/)) {
        if (line.startsWith('event:')) currentEvent = line.slice(6).trim();
        else if (line.startsWith('data:')) data.push(line.slice(5).trimStart());
      }
      dispatch();
    }
    if (flush && buffer.trim()) {
      for (const line of buffer.split(/\r?\n/)) {
        if (line.startsWith('event:')) currentEvent = line.slice(6).trim();
        else if (line.startsWith('data:')) data.push(line.slice(5).trimStart());
      }
      buffer = '';
      dispatch();
    }
  };

  if (response.body?.getReader) {
    const reader = response.body.getReader();
    try {
      while (true) {
        if (options.signal?.aborted) { await reader.cancel(); throw new DOMException('Aborted', 'AbortError'); }
        const { value, done } = await reader.read();
        if (done) break;
        consume(decoder.decode(value, { stream: true }));
      }
      consume(decoder.decode(), true);
    } finally {
      reader.releaseLock();
    }
  } else {
    consume(await response.text(), true);
  }
  if (sawError !== null) throw new Error(sawError);
  if (!sawDone) throw new Error('对话连接提前结束了，没有收到完成标记。请检查服务日志后重试。');
}

export async function getMemories(): Promise<MemoryRecord[]> {
  const response = await request('/memory-agent/search', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ query: '' }),
  });
  const rows = await response.json() as MemoryRecord[];
  return rows.filter((row) => row.role === 'user' && row.job === 'done' && !!row.atoms?.length);
}

export interface MemoryRecord {
  id: string;
  content: string;
  created_at: string | null;
  role?: string;
  job?: string;
  atoms?: { evidence: string; kind: string; state: string; tags?: string[] }[];
  score?: number;
}

export async function updateMemory(id: string, action: 'changed' | 'wrong' | 'forget'): Promise<void> {
  await request('/memory-agent/feedback', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, action }),
  });
}

export async function updateEventPolicy(id: string, policy: 'auto' | 'on_mention' | 'never'): Promise<void> {
  await request('/memory-agent/event-policy', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, policy }),
  });
}

export async function transcribeAudio(blob: Blob, contentType = blob.type || 'audio/webm'): Promise<{ text: string; emotion?: string }> {
  return (await request('/voice/transcribe', {
    method: 'POST', headers: { 'Content-Type': contentType }, body: blob,
  })).json() as Promise<{ text: string; emotion?: string }>;
}

let speechGeneration = 0;
let activePlayer: ReturnType<typeof createAudioPlayer> | null = null;
let activeObjectUrl: string | null = null;
let activeSpeechAbort: AbortController | null = null;
let activeHtmlAudio: HTMLAudioElement | null = null;
let activePlaybackResolve: (() => void) | null = null;

export function stopSpeech(): void {
  speechGeneration += 1;
  activeSpeechAbort?.abort();
  activeSpeechAbort = null;
  activePlaybackResolve?.();
  activePlaybackResolve = null;
  if (activeHtmlAudio) {
    activeHtmlAudio.onended = null;
    activeHtmlAudio.onerror = null;
    activeHtmlAudio.pause();
    activeHtmlAudio = null;
  }
  try { activePlayer?.pause(); activePlayer?.remove(); } catch { /* player may already be released */ }
  activePlayer = null;
  if (activeObjectUrl) URL.revokeObjectURL(activeObjectUrl);
  activeObjectUrl = null;
}

function decodeBase64(value: string): Uint8Array {
  const binary = atob(value);
  const result = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) result[index] = binary.charCodeAt(index);
  return result;
}

function wavFile(pcmParts: Uint8Array[], sampleRate: number): Uint8Array {
  const pcmLength = pcmParts.reduce((total, part) => total + part.length, 0);
  const result = new Uint8Array(44 + pcmLength);
  const view = new DataView(result.buffer);
  const writeText = (offset: number, value: string) => { for (let i = 0; i < value.length; i += 1) result[offset + i] = value.charCodeAt(i); };
  writeText(0, 'RIFF'); view.setUint32(4, 36 + pcmLength, true); writeText(8, 'WAVE');
  writeText(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true);
  view.setUint16(22, 1, true); view.setUint32(24, sampleRate, true); view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true); writeText(36, 'data'); view.setUint32(40, pcmLength, true);
  let offset = 44;
  for (const part of pcmParts) { result.set(part, offset); offset += part.length; }
  return result;
}

function openVoiceStore(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const opening = indexedDB.open(`bramble-local-audio-v1:${storageScope()}`, 1);
    opening.onupgradeneeded = () => opening.result.createObjectStore('recordings');
    opening.onsuccess = () => resolve(opening.result);
    opening.onerror = () => reject(opening.error || new Error('无法打开本地录音库'));
  });
}

export async function saveVoiceAudio(blob: Blob, sourceUri?: string): Promise<string> {
  if (Platform.OS === 'web') {
    const id = `voice_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    const db = await openVoiceStore();
    await new Promise<void>((resolve, reject) => {
      const transaction = db.transaction('recordings', 'readwrite');
      transaction.objectStore('recordings').put(blob, id);
      transaction.oncomplete = () => resolve();
      transaction.onerror = () => reject(transaction.error || new Error('保存本地录音失败'));
    });
    db.close();
    return `idb:${id}`;
  }
  if (!sourceUri) throw new Error('找不到录音文件');
  const name = `bramble-voice-${Date.now()}.${blob.type.includes('wav') ? 'wav' : blob.type.includes('webm') ? 'webm' : 'm4a'}`;
  const source = new File(sourceUri);
  const destination = new File(Paths.document, 'recordings', name);
  destination.parentDirectory.create({ intermediates: true, idempotent: true });
  await source.copy(destination, { overwrite: true });
  return destination.uri;
}

export async function deleteVoiceAudio(uri?: string): Promise<void> {
  if (!uri) return;
  if (uri.startsWith('idb:')) {
    const db = await openVoiceStore();
    await new Promise<void>((resolve, reject) => {
      const transaction = db.transaction('recordings', 'readwrite');
      transaction.objectStore('recordings').delete(uri.slice(4));
      transaction.oncomplete = () => resolve();
      transaction.onerror = () => reject(transaction.error || new Error('删除本地录音失败'));
    });
    db.close();
    return;
  }
  if (Platform.OS !== 'web') { try { new File(uri).delete(); } catch { /* file may already be gone */ } }
}

export async function playVoiceAudio(uri?: string): Promise<void> {
  if (!uri) throw new Error('这条录音没有可播放的本地音频');
  stopSpeech();
  let source = uri;
  if (uri.startsWith('idb:')) {
    const db = await openVoiceStore();
    const blob = await new Promise<Blob | undefined>((resolve, reject) => {
      const transaction = db.transaction('recordings', 'readonly');
      const request = transaction.objectStore('recordings').get(uri.slice(4));
      request.onsuccess = () => resolve(request.result as Blob | undefined);
      request.onerror = () => reject(request.error || new Error('无法读取本地录音'));
    });
    db.close();
    if (!blob) throw new Error('本机找不到这段录音，可能已被系统清理');
    source = URL.createObjectURL(blob);
    activeObjectUrl = source;
  }
  if (Platform.OS === 'web') {
    const url = source;
    const player = new Audio(url);
    activeHtmlAudio = player;
    await new Promise<void>((resolve, reject) => {
      activePlaybackResolve = resolve;
      player.onended = () => resolve();
      player.onerror = () => reject(new Error('无法播放本地录音'));
      void player.play().catch(reject);
    }).finally(() => {
      if (activeHtmlAudio === player) activeHtmlAudio = null;
      activePlaybackResolve = null;
      player.onended = null; player.onerror = null;
    });
    if (activeObjectUrl === url) { URL.revokeObjectURL(url); activeObjectUrl = null; }
    return;
  }
  const player = createAudioPlayer(source);
  activePlayer = player;
  await new Promise<void>((resolve, reject) => {
    activePlaybackResolve = resolve;
    const subscription = player.addListener('playbackStatusUpdate', (status) => {
      if (status.error) { subscription.remove(); reject(new Error(status.error)); }
      else if (status.didJustFinish) { subscription.remove(); resolve(); }
    });
    player.play();
  }).finally(() => { if (activePlayer === player) activePlayer = null; activePlaybackResolve = null; player.remove(); });
}

async function synthesizeSegment(text: string, expression: string | undefined, signal: AbortSignal): Promise<{ pcm: Uint8Array[]; sampleRate: number }> {
  const response = await request('/tts', {
    method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ text, style: 'soft', expression: expression || 'gentle' }), signal,
  });
  if (!(response.headers.get('content-type') || '').includes('text/event-stream')) throw new Error('ChatTTS 没有返回音频流');
  const reader = response.body?.getReader();
  if (!reader) throw new Error('当前客户端无法读取 ChatTTS 音频流');
  const decoder = new TextDecoder();
  const audio: Uint8Array[] = [];
  let buffer = '';
  let sampleRate = 24000;
  let failed = '';
  const consume = (chunk: string) => {
    buffer += chunk;
    let boundary: number;
    while ((boundary = buffer.indexOf('\n\n')) >= 0) {
      const block = buffer.slice(0, boundary); buffer = buffer.slice(boundary + 2);
      const line = block.split(/\r?\n/).find((entry) => entry.startsWith('data:'));
      if (!line) continue;
      const event = JSON.parse(line.slice(5).trim()) as { type?: string; pcm?: string; sampleRate?: number; error?: string };
      if (event.type === 'audio' && event.pcm) { audio.push(decodeBase64(event.pcm)); sampleRate = event.sampleRate || sampleRate; }
      if (event.type === 'error') failed = event.error || 'ChatTTS 合成失败';
    }
  };
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      consume(decoder.decode(value, { stream: true }));
    }
    consume(decoder.decode());
    if (failed) throw new Error(failed);
    if (!audio.length) throw new Error('ChatTTS 没有生成可播放的音频');
  } finally { reader.releaseLock(); }
  return { pcm: audio, sampleRate };
}

function speechParts(text: string): string[] {
  const chunks: string[] = [];
  let current = '';
  for (const sentence of text.match(/[^。！？!?\n]+[。！？!?\n]?/g) || [text]) {
    const trimmed = sentence.trim();
    if (!trimmed) continue;
    if ((current + trimmed).length <= 170) { current += trimmed; continue; }
    if (current) chunks.push(current);
    current = '';
    for (let offset = 0; offset < trimmed.length; offset += 170) chunks.push(trimmed.slice(offset, offset + 170));
  }
  if (current) chunks.push(current);
  return chunks;
}

export async function speakText(text: string, expression?: string): Promise<void> {
  stopSpeech();
  await speakTextParts(text, expression);
}

/** Start TTS as soon as the model has emitted a complete conversational sentence. */
export function createSpeechQueue(expression?: string): { enqueue: (text: string) => void; finish: () => Promise<void> } {
  stopSpeech();
  const generation = speechGeneration;
  const controller = new AbortController();
  activeSpeechAbort = controller;
  let pending = '';
  let chain = Promise.resolve();
  let finished = false;
  const queue = (text: string) => {
    const segment = text.trim();
    if (!segment || generation !== speechGeneration || controller.signal.aborted) return;
    chain = chain.then(() => generation === speechGeneration ? speakSegment(segment, expression, generation, controller) : undefined);
  };
  return {
    enqueue(text: string) {
      if (finished || generation !== speechGeneration) return;
      pending += text;
      // Queue every complete sentence separately; retain an unfinished tail.
      let match: RegExpMatchArray | null;
      while ((match = pending.match(/[。！？!?\n]+/)) && match.index !== undefined) {
        const end = match.index + match[0].length;
        queue(pending.slice(0, end));
        pending = pending.slice(end);
      }
      if (pending.length >= 120) { queue(pending.slice(0, 120)); pending = pending.slice(120); }
    },
    async finish() {
      if (!finished) { finished = true; queue(pending); pending = ''; }
      try { await chain; }
      finally { if (activeSpeechAbort === controller) activeSpeechAbort = null; }
    },
  };
}

async function speakTextParts(text: string, expression?: string): Promise<void> {
  const generation = speechGeneration;
  const controller = new AbortController();
  activeSpeechAbort = controller;
  try {
    for (const part of speechParts(text).slice(0, 8)) await speakSegment(part, expression, generation, controller);
  } finally {
    if (activeSpeechAbort === controller) activeSpeechAbort = null;
  }
}

async function speakSegment(text: string, expression: string | undefined, generation: number, controller: AbortController): Promise<void> {
  if (!text.trim() || generation !== speechGeneration || controller.signal.aborted) return;
  const pcm: Uint8Array[] = [];
  let sampleRate = 24000;
  const result = await synthesizeSegment(text, expression, controller.signal);
  if (generation !== speechGeneration) return;
  pcm.push(...result.pcm); sampleRate = result.sampleRate;
  if (!pcm.length || generation !== speechGeneration) return;
  const bytes = wavFile(pcm, sampleRate);
  if (Platform.OS === 'web') {
    const audioBuffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
    const url = URL.createObjectURL(new Blob([audioBuffer], { type: 'audio/wav' }));
    activeObjectUrl = url;
    const player = new Audio(url);
    activeHtmlAudio = player;
    await new Promise<void>((resolve, reject) => {
      activePlaybackResolve = resolve;
      player.onended = () => resolve();
      player.onerror = () => reject(new Error('ChatTTS 音频播放失败'));
      void player.play().catch(reject);
    }).finally(() => {
      if (activeHtmlAudio === player) activeHtmlAudio = null;
      activePlaybackResolve = null;
      player.onended = null; player.onerror = null;
      if (activeObjectUrl === url) { URL.revokeObjectURL(url); activeObjectUrl = null; }
    });
    return;
  }
  const file = new File(Paths.cache, `xiaoj-${Date.now()}.wav`);
  file.write(bytes);
  const player = createAudioPlayer(file.uri);
  activePlayer = player;
  await new Promise<void>((resolve, reject) => {
    activePlaybackResolve = resolve;
    const subscription = player.addListener('playbackStatusUpdate', (status) => {
      if (status.error) { subscription.remove(); reject(new Error(status.error)); }
      else if (status.didJustFinish) { subscription.remove(); resolve(); }
    });
    player.play();
  }).finally(() => {
    if (activePlayer === player) activePlayer = null;
    activePlaybackResolve = null;
    player.remove();
    try { file.delete(); } catch { /* cache cleanup is best effort */ }
  });
}

