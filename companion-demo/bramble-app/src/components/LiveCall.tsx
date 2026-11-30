import React, { useEffect, useRef, useState } from 'react';
import { Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { getLiveCallStatus, getTtsStatus, liveCallWebSocketUrls, speakText, stopSpeech, type LiveCallStatus } from '@/services/companionApi';
import { useTextSet, useThemeTokens } from '@/components/ui';
import { SPACING } from '@/theme';

type CallPhase = 'idle' | 'connecting' | 'listening' | 'transcribing' | 'replying' | 'speaking' | 'muted' | 'error';
type PlaybackContext = { interrupted: boolean; heard?: string };
type Props = {
  onTranscript: (text: string, controls: { playback: (active: boolean) => void; callPlayback?: PlaybackContext }) => Promise<void>;
  onInterrupt: () => void;
  onError: (message: string) => void;
};

const PHASE_LABEL: Record<CallPhase, string> = {
  idle: '通话会持续收音；说完稍停一下，小棘会接着回应。',
  connecting: '正在连接本机实时语音…',
  listening: '我在听 · 你可以继续说',
  transcribing: '正在识别这句话…',
  replying: '我听到了，正在回应…',
  speaking: '小棘正在说 · 你可以直接开口打断',
  muted: '麦克风已静音',
  error: '通话暂不可用',
};

function makePcmWorkletSource() {
  return `class CallPCMProcessor extends AudioWorkletProcessor {
    constructor(){super();this.phase=0;this.sum=0;this.count=0;this.frame=new Int16Array(512);this.index=0;}
    process(inputs){const input=inputs[0]?.[0];if(!input)return true;for(const value of input){this.sum+=value;this.count++;this.phase+=16000;if(this.phase>=sampleRate){const sample=Math.max(-1,Math.min(1,this.sum/this.count));this.phase-=sampleRate;this.sum=0;this.count=0;this.frame[this.index++]=sample<0?sample*32768:sample*32767;if(this.index===512){this.port.postMessage(this.frame.buffer,[this.frame.buffer]);this.frame=new Int16Array(512);this.index=0;}}}return true;}
  }
  registerProcessor('call-pcm',CallPCMProcessor);`;
}

export function LiveCall({ onTranscript, onInterrupt, onError }: Props) {
  const t = useThemeTokens();
  const ts = useTextSet();
  const [phase, setPhase] = useState<CallPhase>('idle');
  const [elapsed, setElapsed] = useState(0);
  const [muted, setMuted] = useState(false);
  const [error, setError] = useState('');
  const [callStatus, setCallStatus] = useState<LiveCallStatus | null>(null);
  const [frames, setFrames] = useState(0);
  const propsRef = useRef({ onTranscript, onInterrupt, onError });
  propsRef.current = { onTranscript, onInterrupt, onError };
  const activeRef = useRef(false);
  const mutedRef = useRef(false);
  const sessionRef = useRef(0);
  const socketRef = useRef<WebSocket | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const contextRef = useRef<AudioContext | null>(null);
  const inputRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const workletRef = useRef<AudioWorkletNode | null>(null);
  const muteGainRef = useRef<GainNode | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const startedAtRef = useRef(0);
  const interruptedRef = useRef(false);

  const sendControl = (data: Record<string, unknown>) => {
    const socket = socketRef.current;
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(data));
  };

  const playback = (active: boolean) => {
    sendControl({ type: 'playback', active });
    if (activeRef.current && !mutedRef.current) setPhase(active ? 'speaking' : 'listening');
  };

  const stopCall = (message?: string) => {
    sessionRef.current += 1;
    activeRef.current = false;
    if (timerRef.current) clearInterval(timerRef.current);
    timerRef.current = null;
    stopSpeech();
    const socket = socketRef.current;
    socketRef.current = null;
    if (socket && socket.readyState < WebSocket.CLOSING) socket.close();
    workletRef.current?.disconnect();
    inputRef.current?.disconnect();
    muteGainRef.current?.disconnect();
    workletRef.current = null;
    inputRef.current = null;
    muteGainRef.current = null;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    const context = contextRef.current;
    contextRef.current = null;
    if (context && context.state !== 'closed') void context.close().catch(() => undefined);
    mutedRef.current = false;
    setMuted(false);
    setPhase(message ? 'error' : 'idle');
    if (message) {
      setError(message);
      propsRef.current.onError(message);
    }
  };

  useEffect(() => () => stopCall(), []);

  const connect = async () => {
    if (Platform.OS !== 'web' || activeRef.current || typeof window === 'undefined') return;
    const browser = window as Window & typeof globalThis;
    if (!navigator.mediaDevices?.getUserMedia || !browser.AudioWorkletNode || !browser.WebSocket) {
      setError('当前浏览器不支持实时通话，请使用新版 Chrome、Edge 或 Safari。');
      setPhase('error');
      return;
    }
    activeRef.current = true;
    const session = ++sessionRef.current;
    setPhase('connecting');
    setError('');
    setFrames(0);
    let ws: WebSocket | null = null;
    try {
      const [call, tts] = await Promise.all([getLiveCallStatus(), getTtsStatus()]);
      setCallStatus(call);
      if (!call.installed || !call.voice) throw new Error('Pipecat 或本地 Whisper 语音识别尚未就绪。');
      if (!tts.ready) throw new Error(tts.error || 'ChatTTS 还在准备，请稍后再试。');
      const context = new AudioContext();
      contextRef.current = context;
      await context.resume();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
      if (!activeRef.current || session !== sessionRef.current) { stream.getTracks().forEach((track) => track.stop()); return; }
      streamRef.current = stream;
      const moduleUrl = URL.createObjectURL(new Blob([makePcmWorkletSource()], { type: 'text/javascript' }));
      try { await context.audioWorklet.addModule(moduleUrl); } finally { URL.revokeObjectURL(moduleUrl); }
      if (!activeRef.current || session !== sessionRef.current) return;

      const candidates = liveCallWebSocketUrls();
      const failures: string[] = [];
      let opened: WebSocket | null = null;
      // 后端刚重启时本地 Whisper 还在加载，第一次握手会被拒；这类连接级失败隔一会儿重试一轮。
      for (let round = 0; round < 2 && !opened; round += 1) {
        for (const candidate of candidates) {
          const attempt = new WebSocket(candidate);
          try {
            await new Promise<void>((resolve, reject) => {
              const timeout = setTimeout(() => reject(Object.assign(new Error('Pipecat 实时通话连接超时。'), { phase: 'connect' })), 12000);
              let settled = false;
              const fail = (error: Error, phase: 'connect' | 'protocol') => {
                if (settled) return;
                settled = true;
                clearTimeout(timeout);
                reject(Object.assign(error, { phase }));
              };
              attempt.onmessage = (event) => {
                let data: { type?: string; error?: string };
                try { data = JSON.parse(event.data as string) as { type?: string; error?: string }; } catch { return; }
                if (data.type === 'ready') { if (settled) return; settled = true; clearTimeout(timeout); resolve(); }
                else if (data.type === 'error') fail(new Error(data.error || 'Pipecat 实时语音服务失败。'), 'protocol');
              };
              attempt.onerror = () => fail(new Error('无法连接本机 Pipecat WebSocket，请检查 API 地址和后端服务。'), 'connect');
              attempt.onclose = () => fail(new Error('Pipecat 实时语音连接已关闭。'), 'connect');
            });
            opened = attempt;
            break;
          } catch (reason) {
            attempt.onmessage = null;
            attempt.onerror = null;
            attempt.onclose = null;
            if (attempt.readyState < WebSocket.CLOSING) attempt.close();
            const phase = (reason as { phase?: string }).phase;
            failures.push(`${candidate} → ${reason instanceof Error ? reason.message : '连接失败'}`);
            if (!activeRef.current || session !== sessionRef.current) return;
            // 服务已经应答（例如「已有通话」「加载超时」）时换地址没有意义，直接报错。
            if (phase !== 'connect') { round = 2; break; }
          }
        }
        if (!opened && round === 0) await new Promise((r) => setTimeout(r, 1200));
      }
      if (!opened) {
        throw new Error(`实时语音连接失败（已尝试 ${candidates.length} 个地址）。请确认 8790 后端已启动；若页面运行在 3015，可另开终端执行 npm run call:bridge。${failures.length ? ` 详情：${failures.join(' | ')}` : ''}`);
      }
      ws = opened;
      socketRef.current = ws;
      if (!activeRef.current || session !== sessionRef.current) { ws.close(); return; }
      ws.onmessage = (event) => {
        let data: { type?: string; text?: string; frames?: number; error?: string };
        try { data = JSON.parse(event.data as string) as typeof data; } catch { return; }
        if (!activeRef.current || session !== sessionRef.current) return;
        if (data.type === 'input-status' && typeof data.frames === 'number') setFrames(data.frames);
        else if (data.type === 'speech-start' && !mutedRef.current) {
          interruptedRef.current = true;
          propsRef.current.onInterrupt();
          stopSpeech();
          playback(false);
          setPhase('listening');
        } else if (data.type === 'transcribing' && !mutedRef.current) setPhase('transcribing');
        else if (data.type === 'transcript' && !mutedRef.current) {
          const text = data.text?.trim();
          if (!text) { setPhase('listening'); return; }
          const callPlayback = interruptedRef.current ? { interrupted: true, heard: '' } : undefined;
          interruptedRef.current = false;
          setPhase('replying');
          void propsRef.current.onTranscript(text.slice(0, 4000), { playback, callPlayback }).catch((reason: unknown) => {
            const message = reason instanceof Error ? reason.message : '语音对话这一轮没有完成。';
            if (activeRef.current) setError(message);
          });
        } else if (data.type === 'speech-ignored') setPhase('listening');
        else if (data.type === 'error') stopCall(data.error || '实时语音服务出错。');
      };
      ws.onclose = () => { if (activeRef.current && session === sessionRef.current) stopCall('实时语音连接已断开。'); };
      ws.onerror = () => { if (activeRef.current) stopCall('实时语音网络异常，请重新接通。'); };
      sendControl({ type: 'interruption-profile', profile: 'speaker' });

      const source = context.createMediaStreamSource(stream);
      const worklet = new AudioWorkletNode(context, 'call-pcm');
      const muteGain = context.createGain();
      muteGain.gain.value = 0;
      inputRef.current = source;
      workletRef.current = worklet;
      muteGainRef.current = muteGain;
      worklet.port.onmessage = (event) => {
        const socket = socketRef.current;
        if (!activeRef.current || session !== sessionRef.current || socket?.readyState !== WebSocket.OPEN) return;
        if (socket.bufferedAmount > 128000) { stopCall('音频连接拥塞，请重新接通。'); return; }
        socket.send(event.data as ArrayBuffer);
      };
      source.connect(worklet);
      worklet.connect(muteGain);
      muteGain.connect(context.destination);
      stream.getTracks().forEach((track) => { track.onended = () => { if (activeRef.current) stopCall('麦克风已断开。'); }; });
      startedAtRef.current = Date.now();
      timerRef.current = setInterval(() => setElapsed(Math.floor((Date.now() - startedAtRef.current) / 1000)), 1000);
      setElapsed(0);
      setPhase('listening');
      playback(true);
      void speakText('喂，我在呢。你说，我听着。', 'gentle').catch((reason: unknown) => {
        if (activeRef.current) setError(reason instanceof Error ? `通话已接通，ChatTTS 播放失败：${reason.message}` : '通话已接通，但 ChatTTS 播放失败。');
      }).finally(() => playback(false));
    } catch (reason) {
      if (!activeRef.current || session !== sessionRef.current) return;
      const errorName = reason instanceof Error ? reason.name : '';
      const message = reason instanceof Error ? reason.message : '实时通话启动失败。';
      const userMessage = ['NotAllowedError', 'NotFoundError', 'NotReadableError', 'SecurityError'].includes(errorName)
        ? `${message} 请检查浏览器麦克风权限。`
        : message;
      stopCall(userMessage);
    }
  };

  const toggleMute = () => {
    const next = !mutedRef.current;
    mutedRef.current = next;
    setMuted(next);
    streamRef.current?.getAudioTracks().forEach((track) => { track.enabled = !next; });
    sendControl({ type: 'mute', muted: next });
    setPhase(next ? 'muted' : 'listening');
  };

  const interrupt = () => {
    interruptedRef.current = true;
    propsRef.current.onInterrupt();
    stopSpeech();
    sendControl({ type: 'force-listen' });
    setPhase('listening');
  };

  const formatTime = `${String(Math.floor(elapsed / 60)).padStart(2, '0')}:${String(elapsed % 60).padStart(2, '0')}`;
  const active = phase !== 'idle' && phase !== 'error';
  const buttonStyle = (primary = false) => [styles.control, { backgroundColor: primary ? t.accentDeep : t.surface, borderColor: primary ? t.accentDeep : t.line }];

  return (
    <View style={[styles.panel, { backgroundColor: t.surface, borderColor: t.line }]}>
      <View style={styles.heading}>
        <View style={{ flex: 1 }}>
          <Text style={[ts.headline, { color: t.ink }]}>☎ 实时语音通话</Text>
          <Text style={[ts.caption2, { color: t.inkTertiary, marginTop: 3 }]}>{callStatus ? `${callStatus.engine} · ${callStatus.asr || '本地语音识别'} · ChatTTS` : 'Pipecat · 本地语音识别 · ChatTTS'}</Text>
        </View>
        <Text style={[ts.footnote, { color: t.inkSoft }]}>{active ? formatTime : ''}</Text>
      </View>
      <Text accessibilityLiveRegion="polite" style={[ts.footnote, { color: error ? t.berry : t.inkSoft, marginTop: SPACING.sm }]}>{error || PHASE_LABEL[phase]}</Text>
      <View style={styles.controls}>
        {!active ? <Pressable onPress={() => void connect()} accessibilityRole="button" style={buttonStyle(true)}><Text style={[ts.footnote, { color: t.onAccent, fontWeight: '700' }]}>接通，开始说话</Text></Pressable> : <>
          <Pressable onPress={toggleMute} accessibilityRole="button" style={buttonStyle()}><Text style={[ts.footnote, { color: t.ink }]}>{muted ? '恢复麦克风' : '静音'}</Text></Pressable>
          <Pressable onPress={interrupt} accessibilityRole="button" style={buttonStyle()}><Text style={[ts.footnote, { color: t.ink }]}>打断，我来说</Text></Pressable>
          <Pressable onPress={() => sendControl({ type: 'finish' })} accessibilityRole="button" style={buttonStyle()}><Text style={[ts.footnote, { color: t.ink }]}>说完了</Text></Pressable>
          <Pressable onPress={() => stopCall()} accessibilityRole="button" style={buttonStyle()}><Text style={[ts.footnote, { color: t.berry }]}>挂断</Text></Pressable>
        </>}
      </View>
      {active && <Text style={[ts.caption2, { color: t.inkTertiary }]}>已收音 {frames} 帧 · 音频仅用于当前通话，不保存；建议佩戴耳机以减少回声。</Text>}
      {!active && Platform.OS !== 'web' && <Text style={[ts.caption2, { color: t.inkTertiary }]}>当前 Pipecat 实时音频链路使用浏览器 AudioWorklet；Android/iOS 原生采集适配仍待接入。</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: { marginHorizontal: SPACING.lg, marginTop: SPACING.sm, marginBottom: SPACING.xs, borderWidth: StyleSheet.hairlineWidth, borderRadius: 18, padding: SPACING.md },
  heading: { flexDirection: 'row', alignItems: 'center' },
  controls: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.sm, marginVertical: SPACING.sm },
  control: { minHeight: 38, borderWidth: StyleSheet.hairlineWidth, borderRadius: 20, paddingHorizontal: 14, alignItems: 'center', justifyContent: 'center' },
});
