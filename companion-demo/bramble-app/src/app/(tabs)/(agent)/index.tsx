// Personal Agent「小棘」对话页：原小棘模型对话 / 待办卡 / 摘要卡 / 安全守护
import React, { useEffect, useRef, useState } from 'react';
import { Alert, FlatList, KeyboardAvoidingView, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { BreathingDot, Card, Chip, FilterRow, GlowBackdrop, PageHeader, useTextSet, useThemeTokens } from '@/components/ui';
import { useLayoutMetrics } from '@/hooks/useLayoutMetrics';
import { generateReply, HELPLINES, isDangerInput } from '@/services/agentEngine';
import { clearServerHistory, createSpeechQueue, loadHistory, speakText, stopSpeech, streamChat, transcribeAudio, updateEventPolicy, updateMemory, type MemorySource } from '@/services/companionApi';
import { LiveCall } from '@/components/LiveCall';
import { AudioModule, RecordingPresets, useAudioRecorder } from 'expo-audio';
import { RADIUS, SPACING } from '@/theme';
import type { ChatMessage } from '@/types';

const TEXT_ONLY = !!(globalThis as typeof globalThis & { __TRIAL_TEXT_ONLY__?: boolean }).__TRIAL_TEXT_ONLY__;
const QUICKS = ['帮我记个待办', '总结这段话', '今天有点累', '讲个森林小故事'];
const SAFETY_REPLY_PATTERN = /有没有伤害自己的打算|已经做了让自己受伤|担心自己会付诸行动/;
const SAFETY_PROMPT = '你现在有没有伤害自己的打算，或者已经做了让自己受伤的事？如果担心自己会付诸行动，请尽快让可信任的人陪着你，并联系当地紧急或专业支持。';
export default function AgentIndex() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { ready, appVersion, chats, pushChat, updateChat, replaceChats, personality, replyLen, addTodo, motionOn } = useAppState();
  const m = useLayoutMetrics();
  const insets = useSafeAreaInsets();
  const [input, setInput] = useState('');
  const [typing, setTyping] = useState(false);
  const [recording, setRecording] = useState(false);
  const [serviceError, setServiceError] = useState('');
  const [teenCareNotice, setTeenCareNotice] = useState(false);
  const [safetyNotice, setSafetyNotice] = useState(false);
  const [showLiveCall, setShowLiveCall] = useState(false);
  const listRef = useRef<FlatList<ChatMessage>>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const historyLoadedRef = useRef(false);
  const recordingRef = useRef(false);
  const voiceStartRef = useRef(false);
  const safetyPromptShownRef = useRef(false);
  const mediaRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const mediaChunksRef = useRef<Blob[]>([]);
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);

  useEffect(() => {
    if (!ready || historyLoadedRef.current) return;
    historyLoadedRef.current = true;
    let active = true;
    void loadHistory().then((history) => {
      if (!active) return;
      replaceChats(history.map((item, index) => ({
        id: `remote_${index}_${Date.now()}`,
        role: item.role === 'user' ? 'user' : 'agent',
        kind: 'text', text: item.content,
        memorySources: item.memorySources,
        createdAt: Date.now() - (history.length - index),
      })));
    }).catch((error: unknown) => {
      if (active) setServiceError(error instanceof Error ? error.message : '连接小棘服务失败');
    });
    return () => { active = false; };
  }, [ready]);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
      abortRef.current?.abort();
      stopSpeech();
      mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  useEffect(() => {
    if (chats.length > 0) {
      timerRef.current = setTimeout(() => listRef.current?.scrollToEnd({ animated: true }), 80);
    }
  }, [chats, typing]);

  const send = async (raw?: string, call?: { playback: (active: boolean) => void; callPlayback?: { interrupted: boolean; heard?: string } }) => {
    const text = (raw ?? input).trim();
    if (!text || (typing && !call)) return;
    const userMessage: ChatMessage = { id: `user_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`, role: 'user', kind: 'text', text, createdAt: Date.now() };
    setInput('');

    const danger = isDangerInput(text);
    const localRule = generateReply(text, appVersion, personality, replyLen);
    setTyping(true);
    setServiceError('');
    const responseId = `reply_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    replaceChats([...chats, userMessage, { id: responseId, role: 'agent', kind: 'text', text: '', pending: true, createdAt: Date.now() }]);
    const controller = new AbortController();
    abortRef.current = controller;
    let answer = '';
    let replyExpression = 'gentle';
    safetyPromptShownRef.current = false;
    const speechQueue = call ? createSpeechQueue(replyExpression) : null;
    try {
      await streamChat(text, {
        signal: controller.signal,
        mode: 'listen',
        ...(call ? { channel: 'voice-call' as const, callPlayback: call.callPlayback } : {}),
        onText: (part) => {
          answer += part;
          updateChat(responseId, { text: answer, pending: true });
          if (!safetyPromptShownRef.current && SAFETY_REPLY_PATTERN.test(answer)) {
            safetyPromptShownRef.current = true;
            setSafetyNotice(true);
            Alert.alert('先确认一下你的安全', SAFETY_PROMPT, [{ text: '我知道了' }]);
          }
          if (call) call.playback(true);
          speechQueue?.enqueue(part);
        },
        onExpression: (expression) => { replyExpression = expression; updateChat(responseId, { expression }); },
        onSafety: (risk) => {
          if (risk.immediate === true && !safetyPromptShownRef.current) {
            safetyPromptShownRef.current = true;
            setSafetyNotice(true);
            Alert.alert('先确认一下你的安全', SAFETY_PROMPT, [{ text: '我知道了' }]);
          }
        },
        onDone: (done) => updateChat(responseId, { memorySources: done.memorySources || [], pending: false }),
      });
      if (!answer.trim()) throw new Error('模型结束了回复，但没有返回文字内容。请再试一次。');
      updateChat(responseId, { pending: false, text: answer });
      if (answer.trim()) {
        if (call) {
          call.playback(true);
          try { await speechQueue?.finish(); }
          catch (error) { setServiceError(error instanceof Error ? `文字回复已收到，ChatTTS 播放失败：${error.message}` : '文字回复已收到，ChatTTS 播放失败。'); }
          finally { call.playback(false); }
        } else if(!TEXT_ONLY) void speakText(answer, replyExpression).catch((error: unknown) => {
          setServiceError(error instanceof Error ? `文字回复已收到，ChatTTS 播放失败：${error.message}` : '文字回复已收到，ChatTTS 播放失败。可点回复下方的播放按钮重试。');
        });
      }
      if (localRule.kind === 'todo' && localRule.todo) {
        addTodo({ title: localRule.todo.title, timeText: localRule.todo.timeText });
      }
      if (danger && appVersion === 'teen') setTeenCareNotice(true);
    } catch (error) {
      if (call) void speechQueue?.finish().catch(() => undefined);
      if (controller.signal.aborted) { updateChat(responseId, { pending: false }); return; }
      const message = error instanceof Error ? error.message : '小棘服务暂时没有回应';
      setServiceError(message);
      const fallback = localRule.text?.trim();
      updateChat(responseId, {
        pending: false,
        kind: 'text',
        text: fallback
          ? `${fallback}\n\n（本次暂由本地陪伴回复接住你；原小棘模型暂时未连上：${message}）`
          : `我刚才没能接上原小棘对话服务：${message}\n\n你的消息还在这里，服务恢复后可以再发一次。`,
      });
    } finally {
      const ownsSlot = abortRef.current === controller;
      if (ownsSlot) abortRef.current = null;
      if (ownsSlot) setTyping(false);
    }
  };

  const startVoice = async () => {
    if (recordingRef.current || typing) return;
    recordingRef.current = true;
    voiceStartRef.current = true;
    try {
      setServiceError('');
      if (Platform.OS === 'web') {
        if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') throw new Error('当前浏览器不支持录音，请使用新版 Chrome、Edge 或 Safari。');
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        if (!recordingRef.current) { stream.getTracks().forEach((track) => track.stop()); return; }
        mediaStreamRef.current = stream;
        const media = new MediaRecorder(stream);
        mediaChunksRef.current = [];
        media.ondataavailable = (event) => { if (event.data.size) mediaChunksRef.current.push(event.data); };
        mediaRef.current = media;
        media.start();
      } else {
        const permission = await AudioModule.requestRecordingPermissionsAsync();
        if (!permission.granted) throw new Error('需要允许麦克风权限才能语音输入。');
        await recorder.prepareToRecordAsync();
        if (!recordingRef.current) return;
        recorder.record();
      }
      setRecording(true);
    } catch (error) {
      recordingRef.current = false;
      setServiceError(error instanceof Error ? error.message : '无法开始录音');
    } finally {
      voiceStartRef.current = false;
    }
  };

  const stopVoice = async () => {
    if (!recordingRef.current) return;
    recordingRef.current = false;
    setRecording(false);
    if (voiceStartRef.current) return;
    try {
      let blob: Blob;
      let contentType = 'audio/mp4';
      if (Platform.OS === 'web') {
        const media = mediaRef.current;
        if (!media) return;
        blob = await new Promise<Blob>((resolve, reject) => {
          media.onstop = () => resolve(new Blob(mediaChunksRef.current, { type: media.mimeType || 'audio/webm' }));
          media.onerror = () => reject(new Error('浏览器录音失败，请重试。'));
          media.stop();
        });
        contentType = blob.type || 'audio/webm';
        mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
        mediaStreamRef.current = null;
        mediaRef.current = null;
      } else {
        await recorder.stop();
        if (!recorder.uri) throw new Error('没有生成录音文件，请再试一次。');
        const file = await fetch(recorder.uri);
        blob = await file.blob();
      }
      if (!blob.size) throw new Error('这段录音是空的，再说一次吧。');
      const result = await transcribeAudio(blob, contentType);
      if (!result.text.trim()) throw new Error('我没有听清楚，可以再说一遍吗？');
      setInput((current) => current ? `${current} ${result.text}` : result.text);
    } catch (error) {
      setServiceError(error instanceof Error ? error.message : '语音识别失败，请检查本地语音服务。');
    }
  };

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <GlowBackdrop />
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={[styles.kav, m.isWide && styles.wideBody]}>
        <View style={styles.pad}>
          <PageHeader
            title="小棘"
            onBack={() => router.back()}
            right={<View style={{ flexDirection: 'row', alignItems: 'center', gap: SPACING.sm }}>
              <Pressable onPress={() => setShowLiveCall((value) => !value)} hitSlop={8} style={[styles.headerBtn, TEXT_ONLY && {display:'none'}]}><Text style={[ts.footnote, { color: t.accentDeep, fontWeight: '700' }]}>{showLiveCall ? '收起通话' : '☎ 通话'}</Text></Pressable>
              <Pressable onPress={() => router.push('/(tabs)/(agent)/settings')} hitSlop={8} style={styles.headerBtn}><Text style={[ts.footnote, { color: t.accentDeep, fontWeight: '600' }]}>设置</Text></Pressable>
            </View>}
          />
        </View>

        {showLiveCall && <LiveCall
          onTranscript={async (text, controls) => { await send(text, controls); }}
          onInterrupt={() => { abortRef.current?.abort(); stopSpeech(); }}
          onError={setServiceError}
        />}

        {teenCareNotice && (
          <View style={[styles.noticeBar, { backgroundColor: t.gold + '33' }]}>
            <Text style={[ts.footnote, { color: t.ink, flex: 1 }]}>💛 已建议家长多关注一下你（仅提示，不含聊天内容）</Text>
            <Pressable hitSlop={10} onPress={() => setTeenCareNotice(false)}><Text style={{ color: t.inkTertiary }}>✕</Text></Pressable>
          </View>
        )}
        {!!serviceError && (
          <View style={[styles.noticeBar, { backgroundColor: t.gold + '33' }]}>
            <Text style={[ts.footnote, { color: t.ink, flex: 1 }]}>{serviceError}</Text>
            <Pressable hitSlop={10} onPress={() => setServiceError('')}><Text style={{ color: t.inkTertiary }}>✕</Text></Pressable>
          </View>
        )}
        {safetyNotice && (
          <View style={[styles.safetyNotice, { backgroundColor: t.berry }]} accessibilityRole="alert">
            <Text style={[ts.footnote, { color: t.onAccent, flex: 1, lineHeight: 20 }]}>先确认一下你的安全：请让可信任的人陪在身边，并联系当地紧急或专业支持。</Text>
            <Pressable hitSlop={10} onPress={() => setSafetyNotice(false)}><Text style={{ color: t.onAccent, fontSize: 18 }}>✕</Text></Pressable>
          </View>
        )}

        <FlatList
          ref={listRef}
          data={chats}
          keyExtractor={(item) => item.id}
          contentContainerStyle={styles.chatList}
          ListEmptyComponent={
            <View style={styles.emptyWrap}>
              <View style={styles.emptyIconWrap}>
                <BreathingDot size={54} color={t.accent} />
                <Text style={styles.emptyHog}>🦔</Text>
              </View>
              <Text style={[ts.title2, { color: t.ink, marginTop: SPACING.md }]}>嗨，我是小棘</Text>
              <Text style={[ts.subheadline, { color: t.inkSoft, marginTop: 6, textAlign: 'center', lineHeight: (ts.subheadline.lineHeight ?? 20) + 4 }]}>
                {appVersion === 'teen'
                  ? '外放陪伴模式：故事、百科、好习惯，都可以跟我聊。'
                  : '耳机悄悄话模式：情绪、压力、关系、职场，我认真听。'}
              </Text>
              <Card style={{ marginTop: SPACING.xl, alignSelf: 'stretch' }}>
                <Text style={[ts.footnote, { color: t.inkSoft, lineHeight: (ts.footnote.lineHeight ?? 16) + 6 }]}>
                  试试对我说：{'\n'}· 「明天下午三点提醒我交周报」→ 生成待办卡片{'\n'}· 粘贴一段长文字 → 帮你抓重点{'\n'}· 「今天有点累」→ 接住你的情绪
                </Text>
              </Card>
            </View>
          }
          renderItem={({ item }) => <Bubble msg={item} onSpeak={() => void speakText(item.text, item.expression).catch((error: unknown) => setServiceError(error instanceof Error ? error.message : 'ChatTTS 播放失败'))} />}
        />

        {typing && chats[chats.length - 1]?.text === '' && (
          <View style={styles.typingRow}>
            <View style={[styles.typingDot, { backgroundColor: t.inkTertiary }]} />
            <View style={[styles.typingDot, { backgroundColor: t.inkTertiary, opacity: 0.6 }]} />
            <View style={[styles.typingDot, { backgroundColor: t.inkTertiary, opacity: 0.3 }]} />
          </View>
        )}

        {chats.length === 0 && (
          <View style={styles.quickWrap}>
            <FilterRow>
              {QUICKS.map((q) => (
                <Chip key={q} label={q} onPress={() => send(q)} />
              ))}
            </FilterRow>
          </View>
        )}

        <View style={[styles.inputBar, { borderTopColor: t.line, backgroundColor: t.surface, paddingBottom: Math.max(insets.bottom, SPACING.sm) }]}>
          <Pressable onPressIn={() => void startVoice()} onPressOut={() => void stopVoice()} disabled={typing} accessibilityRole="button" accessibilityLabel="按住说话" style={[styles.micBtn, TEXT_ONLY && {display:'none'}, { backgroundColor: recording ? t.berry : t.surfaceAlt }]}>
            <Text style={[ts.callout, { color: recording ? t.onAccent : t.accentDeep }]}>{recording ? '●' : '🎙'}</Text>
          </Pressable>
          <TextInput
            value={input}
            onChangeText={setInput}
            placeholder={appVersion === 'teen' ? '想聊点什么？故事 / 百科 / 好习惯…' : '说给我听，只在这里…'}
            placeholderTextColor={t.inkTertiary}
            multiline
            maxLength={500}
            style={[styles.input, ts.body, { color: t.ink, backgroundColor: t.surfaceAlt }]}
          />
          <Pressable
            onPress={() => send()}
            disabled={!input.trim() || typing}
            style={({ pressed }) => [styles.sendBtn, { backgroundColor: !input.trim() || typing ? t.line : t.accentDeep }, pressed && { opacity: 0.8 }]}
          >
            <Text style={[ts.callout, { color: t.onAccent, fontWeight: '600' }]}>发送</Text>
          </Pressable>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

function Bubble({ msg, onSpeak }: { msg: ChatMessage; onSpeak: () => void }) {
  const t = useThemeTokens();
  const ts = useTextSet();
  const isUser = msg.role === 'user';
  return (
    <View style={[styles.bubbleRow, isUser ? styles.rowRight : styles.rowLeft]}>
      {!isUser && <Text style={styles.hogMark}>{msg.pending ? '🦔' : expressionFace(msg.expression)}</Text>}
      <View style={{ maxWidth: '82%', flexShrink: 1 }}>
        <View
          style={[
            styles.bubble,
            isUser ? { backgroundColor: t.accentDeep, borderBottomRightRadius: 6 } : { backgroundColor: t.surface, borderWidth: StyleSheet.hairlineWidth, borderColor: t.line, borderBottomLeftRadius: 6 },
          ]}
        >
          <Text style={[ts.body, { color: isUser ? t.onAccent : t.ink, lineHeight: (ts.body.lineHeight ?? 22) + 2 }]}>{msg.pending && !msg.text ? '…' : msg.text}</Text>
        </View>

        {!isUser && !!msg.memorySources?.length && <MemoryCitation sources={msg.memorySources} />}
        {!TEXT_ONLY && !isUser && !msg.pending && !!msg.text && <Pressable onPress={onSpeak} accessibilityRole="button" style={{ alignSelf: 'flex-start', paddingVertical: 5, paddingHorizontal: 3 }}><Text style={[ts.caption2, { color: t.accentDeep }]}>🔊 用 ChatTTS 听一遍</Text></Pressable>}

        {msg.kind === 'care' && (
          <Card style={{ marginTop: SPACING.sm, borderWidth: 1, borderColor: t.berry }}>
            <Text style={[ts.footnote, { color: t.berry, fontWeight: '700', marginBottom: 6 }]}>🆘 求助资源（24 小时都在）</Text>
            {HELPLINES.map((h) => (
              <Pressable
                key={h.number}
                onPress={() => Alert.alert(h.name, `拨打 ${h.number}？`)}
                style={({ pressed }) => [styles.hotlineRow, pressed && { opacity: 0.7 }]}
              >
                <Text style={[ts.subheadline, { color: t.ink, flex: 1 }]}>{h.name}</Text>
                <Text style={[ts.subheadline, { color: t.accentDeep, fontWeight: '600' }]}>{h.number} 📞</Text>
              </Pressable>
            ))}
          </Card>
        )}

        {msg.kind === 'summary' && (
          <View style={[styles.tagLine, { borderColor: t.line }]}>
            <Text style={[ts.caption2, { color: t.inkTertiary }]}>📋 摘要卡片 · 由小棘整理</Text>
          </View>
        )}
      </View>
    </View>
  );
}

function expressionFace(value?: string) {
  const faces: Record<string, string> = { happy: '🦔😊', gentle: '🦔', listening: '🦔👂', sleepy: '🦔😴', curious: '🦔✨', concerned: '🦔💛' };
  return faces[value || ''] || '🦔';
}

function MemoryCitation({ sources }: { sources: MemorySource[] }) {
  const t = useThemeTokens();
  const ts = useTextSet();
  const [open, setOpen] = useState(false);
  const [status, setStatus] = useState('');
  const source = sources[0];
  const run = async (action: 'changed' | 'wrong' | 'forget') => {
    try {
      await updateMemory(source.id, action);
      setStatus(action === 'changed' ? '已标记为变化，旧内容会从后续召回中降下去。' : action === 'wrong' ? '已标记为记错，后续不会再用这条内容。' : '已忘掉这条原话及关联事实。');
    } catch (error) { setStatus(error instanceof Error ? error.message : '更新记忆失败'); }
  };
  const quiet = async () => {
    if (!source.event) { setStatus('这条记忆没有关联事件，暂时无法设置主动提及规则。'); return; }
    try { await updateEventPolicy(source.event.id, 'on_mention'); setStatus('好，以后等你主动聊到它时再接着说。'); }
    catch (error) { setStatus(error instanceof Error ? error.message : '更新事件设置失败'); }
  };
  return (
    <View style={[styles.memorySource, { borderColor: t.line, backgroundColor: t.surface }]}>
      <Pressable onPress={() => setOpen((value) => !value)} accessibilityRole="button">
        <Text style={[ts.caption2, { color: t.accentDeep, fontWeight: '600' }]}>💭 想起你说过的一件事　{open ? '收起' : '展开'}</Text>
      </Pressable>
      {open && <>
        <Text style={[ts.footnote, { color: t.inkSoft, marginTop: 8 }]}>{source.quote}</Text>
        <Text style={[ts.caption2, { color: t.inkTertiary, marginTop: 5 }]}>{source.recordedAt ? new Date(source.recordedAt).toLocaleString() : '记录时间未知'}</Text>
        <View style={styles.memoryActions}>
          <Pressable onPress={() => void run('changed')}><Text style={[ts.caption2, { color: t.inkSoft }]}>现在变了</Text></Pressable>
          <Pressable onPress={() => void run('wrong')}><Text style={[ts.caption2, { color: t.inkSoft }]}>记错了</Text></Pressable>
          {source.event && <Pressable onPress={() => void quiet()}><Text style={[ts.caption2, { color: t.inkSoft }]}>以后别主动提</Text></Pressable>}
          <Pressable onPress={() => Alert.alert('忘掉这件事？', '这条原话及其关联记忆将不再用于回复。', [{ text: '取消', style: 'cancel' }, { text: '忘掉', style: 'destructive', onPress: () => void run('forget') }])}><Text style={[ts.caption2, { color: t.berry }]}>忘掉</Text></Pressable>
        </View>
        {!!status && <Text style={[ts.caption2, { color: t.inkTertiary, marginTop: 6 }]}>{status}</Text>}
      </>}
    </View>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  kav: { flex: 1 },
  wideBody: { maxWidth: 640, width: '100%', alignSelf: 'center' },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  headerBtn: { minWidth: 44, minHeight: 44, alignItems: 'center', justifyContent: 'center' },
  chatList: { padding: SPACING.lg, paddingBottom: SPACING.sm },
  noticeBar: { flexDirection: 'row', alignItems: 'center', marginHorizontal: SPACING.lg, marginTop: SPACING.sm, borderRadius: RADIUS.control, paddingHorizontal: SPACING.md, paddingVertical: 9, gap: 8 },
  safetyNotice: { flexDirection: 'row', alignItems: 'center', marginHorizontal: SPACING.lg, marginTop: SPACING.sm, borderRadius: RADIUS.control, paddingHorizontal: SPACING.md, paddingVertical: 12, gap: 8, zIndex: 10 },
  emptyWrap: { alignItems: 'center', justifyContent: 'center', paddingTop: 48, paddingHorizontal: SPACING.lg },
  emptyIconWrap: { width: 72, height: 72, alignItems: 'center', justifyContent: 'center' },
  emptyHog: { position: 'absolute', fontSize: 36 },
  emptyTitle: {},
  emptyBody: {},
  bubbleRow: { flexDirection: 'row', marginBottom: SPACING.md },
  rowLeft: { justifyContent: 'flex-start' },
  rowRight: { justifyContent: 'flex-end' },
  hogMark: { fontSize: 18, marginRight: 6, alignSelf: 'flex-end' },
  bubble: { borderRadius: 18, paddingHorizontal: SPACING.md, paddingVertical: 9 },
  tagLine: { borderStyle: 'dashed', borderWidth: 1, borderRadius: 8, paddingHorizontal: 8, paddingVertical: 3, marginTop: 6, alignSelf: 'flex-start' },
  hotlineRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 7 },
  typingRow: { flexDirection: 'row', paddingHorizontal: 26, marginBottom: SPACING.sm },
  typingDot: { width: 7, height: 7, borderRadius: 4, marginHorizontal: 2.5 },
  quickWrap: { paddingHorizontal: SPACING.lg, marginBottom: SPACING.sm },
  inputBar: { flexDirection: 'row', alignItems: 'flex-end', padding: SPACING.md, borderTopWidth: StyleSheet.hairlineWidth, gap: SPACING.sm },
  input: { flex: 1, borderRadius: RADIUS.pill, paddingHorizontal: SPACING.lg, paddingVertical: 10, maxHeight: 110, minHeight: 44 },
  micBtn: { width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center' },
  sendBtn: { minWidth: 60, minHeight: 44, borderRadius: RADIUS.pill, alignItems: 'center', justifyContent: 'center', paddingHorizontal: SPACING.lg },
  memorySource: { marginTop: 7, padding: 9, borderWidth: StyleSheet.hairlineWidth, borderRadius: 10, maxWidth: '100%' },
  memoryActions: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.md, marginTop: 10 },
});
