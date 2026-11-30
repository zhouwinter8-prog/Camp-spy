// 记录页：心情日记 / 悄悄话 / 记忆伙伴 三子页签 + 月度解锁进度环
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Alert, Animated, Easing, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { BreathingDot, Card, Chip, EmptyState, FilterRow, GlowBackdrop, PrimaryButton, RingProgress, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useLayoutMetrics } from '@/hooks/useLayoutMetrics';
import { DIARY_STICKERS, RADIUS, SPACING, moodOf } from '@/theme';
import type { DiaryEntry } from '@/types';
import { AudioModule, RecordingPresets, useAudioRecorder } from 'expo-audio';
import { deleteVoiceAudio, getMemories, playVoiceAudio, saveVoiceAudio, transcribeAudio, updateMemory, type MemoryRecord } from '@/services/companionApi';

type Tab = 'diary' | 'whisper' | 'memory';

const MEMORY_EMOJI: Record<string, string> = { birthday: '🎂', promise: '🤝', emotion: '💭', like: '💚' };

export default function JournalIndex() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { diaries, voices, addVoice, removeVoice, removeDiary } = useAppState();
  const m = useLayoutMetrics();
  const [tab, setTab] = useState<Tab>('diary');
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [voiceError, setVoiceError] = useState('');
  const [serverMemories, setServerMemories] = useState<MemoryRecord[]>([]);
  const [memoryStatus, setMemoryStatus] = useState('');

  const monthCount = useMemo(
    () => diaries.filter((d) => d.date.slice(0, 7) === new Date().toISOString().slice(0, 7)).length,
    [diaries],
  );

  // 日历数据：当月网格
  const calendar = useMemo(() => {
    const now = new Date();
    const year = now.getFullYear();
    const month = now.getMonth();
    const first = new Date(year, month, 1);
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const startOffset = (first.getDay() + 6) % 7; // 周一开头
    const cells: { day: number | null; dateStr: string | null; mood?: DiaryEntry }[] = [];
    for (let i = 0; i < startOffset; i++) cells.push({ day: null, dateStr: null });
    for (let d = 1; d <= daysInMonth; d++) {
      const ds = `${year}-${`${month + 1}`.padStart(2, '0')}-${`${d}`.padStart(2, '0')}`;
      const entry = diaries.find((x) => x.date === ds);
      cells.push({ day: d, dateStr: ds, mood: entry });
    }
    return cells;
  }, [diaries]);

  const confirmDeleteDiary = (entry: DiaryEntry) => {
    Alert.alert('删除这篇日记？', '删除后无法恢复。', [
      { text: '取消', style: 'cancel' },
      { text: '删除', style: 'destructive', onPress: () => removeDiary(entry.id) },
    ]);
  };

  const playRecording = async (id: string, uri?: string) => {
    if (playingId) return;
    setPlayingId(id);
    try { await playVoiceAudio(uri); }
    catch (error) { setVoiceError(error instanceof Error ? error.message : '无法播放本地录音'); }
    finally { setPlayingId(null); }
  };

  const removeRecording = async (id: string, uri?: string) => {
    await deleteVoiceAudio(uri).catch(() => undefined);
    removeVoice(id);
  };

  useEffect(() => {
    if (tab !== 'memory') return;
    let active = true;
    void getMemories().then((items) => { if (active) { setServerMemories(items); setMemoryStatus(''); } })
      .catch((error: unknown) => { if (active) setMemoryStatus(error instanceof Error ? error.message : '无法读取小棘记忆'); });
    return () => { active = false; };
  }, [tab]);

  const memoryAction = async (item: MemoryRecord, action: 'changed' | 'wrong' | 'forget') => {
    try {
      await updateMemory(item.id, action);
      setServerMemories((items) => items.filter((entry) => entry.id !== item.id));
      setMemoryStatus(action === 'changed' ? '已记录这件事有变化。' : action === 'wrong' ? '已标记为记错，不再用于回复。' : '这条原话和关联记忆已忘掉。');
    } catch (error) { setMemoryStatus(error instanceof Error ? error.message : '记忆更新失败'); }
  };

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <GlowBackdrop />
      <ScrollView
        contentContainerStyle={[styles.body, { paddingBottom: SPACING.xl }, m.isWide && styles.wideBody]}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.headRow}>
          <View style={{ flex: 1 }}>
            <Text style={[ts.largeTitle, { color: t.ink }]}>记录</Text>
            <Text style={[ts.caption, { color: t.inkSoft, marginTop: 4 }]}>本月写满 10 篇，解锁新配饰与新内容包</Text>
          </View>
          <RingProgress size={56} stroke={7} progress={monthCount / 10} color={t.accent}>
            <Text style={[ts.caption, { color: t.accentDeep, fontWeight: '700' }]}>{monthCount}/10</Text>
          </RingProgress>
        </View>

        <FilterRow style={{ marginTop: SPACING.md }}>
          <Chip label="心情日记" selected={tab === 'diary'} onPress={() => setTab('diary')} />
          <Chip label="悄悄话" selected={tab === 'whisper'} onPress={() => setTab('whisper')} />
          <Chip label="记忆伙伴" selected={tab === 'memory'} onPress={() => setTab('memory')} />
        </FilterRow>

        {/* ── 心情日记 ── */}
        {tab === 'diary' && (
          <>
            <Card style={{ marginTop: SPACING.md }}>
              <View style={styles.calHead}>
                {['一', '二', '三', '四', '五', '六', '日'].map((w) => (
                  <Text key={w} style={[ts.caption2, { flex: 1, textAlign: 'center', color: t.inkTertiary }]}>{w}</Text>
                ))}
              </View>
              <View style={styles.calGrid}>
                {calendar.map((c, i) => (
                  <View key={i} style={styles.calCell}>
                    {c.day !== null && (
                      <View style={[styles.calDay, c.mood ? { backgroundColor: moodOf(c.mood.mood).color + '33' } : null]}>
                        <Text style={[ts.caption2, { color: t.ink }]}>{c.day}</Text>
                        {c.mood && <Text style={styles.calMood}>{moodOf(c.mood.mood).emoji}</Text>}
                      </View>
                    )}
                  </View>
                ))}
              </View>
            </Card>

            <PrimaryButton label="✏️ 写日记" onPress={() => router.push('/(tabs)/(journal)/write')} style={{ marginTop: SPACING.md }} />

            <SectionTitle title={`时间线（${diaries.length}）`} />
            {diaries.length === 0 ? (
              <EmptyState emoji="🍃" text="还没有日记。哪怕一个词，也是被接住的心情。" action={<Chip label="写下第一篇" selected onPress={() => router.push('/(tabs)/(journal)/write')} />} />
            ) : (
              <Card style={{ paddingVertical: SPACING.xs }}>
                {diaries.map((d, idx) => (
                  <View key={d.id}>
                    <Pressable
                      onPress={() => router.push({ pathname: '/(tabs)/(journal)/write', params: { id: d.id } })}
                      style={({ pressed }) => [styles.diaryRow, pressed && { backgroundColor: t.bgGrouped }]}
                    >
                      <Text style={styles.diaryEmoji}>{moodOf(d.mood).emoji}</Text>
                      <View style={{ flex: 1 }}>
                        <Text style={[ts.caption, { color: t.inkTertiary }]}>{d.date} · {moodOf(d.mood).label}</Text>
                        <Text style={[ts.subheadline, { color: t.ink, marginTop: 2 }]} numberOfLines={2}>
                          {d.content}
                        </Text>
                      </View>
                      {d.imageIndex !== undefined && <Text style={styles.sticker}>{DIARY_STICKERS[d.imageIndex] ?? '🌸'}</Text>}
                      <Pressable hitSlop={10} onPress={() => confirmDeleteDiary(d)} style={styles.delBtn}>
                        <Text style={{ color: t.inkTertiary, fontSize: 15 }}>✕</Text>
                      </Pressable>
                    </Pressable>
                    {idx < diaries.length - 1 && <View style={[styles.rowSep, { backgroundColor: t.line, marginLeft: SPACING.lg + 32 + SPACING.md }]} />}
                  </View>
                ))}
              </Card>
            )}
          </>
        )}

        {/* ── 悄悄话 ── */}
        {tab === 'whisper' && (
          <>
            <View style={[styles.privacyBar, { backgroundColor: t.surfaceAlt }]}>
              <BreathingDot size={8} color={t.accent} />
              <Text style={[ts.footnote, { color: t.inkSoft, marginLeft: 8, flex: 1 }]}>录音保存在设备；仅发送到本机小棘识别，不上传云端</Text>
            </View>
            <WhisperRecorder onRecorded={addVoice} />
            {!!voiceError && <Text style={[ts.footnote, { color: t.berry, marginTop: SPACING.sm }]}>{voiceError}</Text>}
            <SectionTitle title={`信箱（${voices.length}）`} />
            {voices.length === 0 ? (
              <EmptyState emoji="🤫" text="还没有悄悄话。按住上面的按钮，把说不出口的话先说给它。" />
            ) : (
              <Card style={{ paddingVertical: SPACING.xs }}>
                {voices.map((v, idx) => (
                  <View key={v.id}>
                    <View style={styles.voiceRow}>
                      <Pressable onPress={() => void playRecording(v.id, v.uri)} style={({ pressed }) => [styles.playBtn, { backgroundColor: playingId === v.id ? t.accent : t.accentDeep }, pressed && { opacity: 0.85 }]}>
                        <Text style={{ color: t.onAccent, fontSize: 13 }}>{playingId === v.id ? 'Ⅱ' : '▶︎'}</Text>
                      </Pressable>
                      <View style={{ flex: 1 }}>
                        <Text style={[ts.subheadline, { color: t.ink }]}>{v.date} · {v.durationSec}"</Text>
                        {!!v.transcript && <Text style={[ts.footnote, { color: t.inkSoft, marginTop: 3 }]} numberOfLines={3}>{v.transcript}</Text>}
                        <View style={styles.waveRow}>
                          {[6, 10, 14, 8, 12, 16, 9, 13, 7, 11].map((h, i) => (
                            <View key={i} style={[styles.waveBar, { height: h, backgroundColor: playingId === v.id ? t.accent : t.line }]} />
                          ))}
                        </View>
                      </View>
                      <Pressable hitSlop={10} onPress={() => void removeRecording(v.id, v.uri)} style={styles.delBtn}>
                        <Text style={{ color: t.inkTertiary, fontSize: 15 }}>✕</Text>
                      </Pressable>
                    </View>
                    {idx < voices.length - 1 && <View style={[styles.rowSep, { backgroundColor: t.line, marginLeft: SPACING.lg + 44 + SPACING.md }]} />}
                  </View>
                ))}
              </Card>
            )}
          </>
        )}

        {/* ── 记忆伙伴 ── */}
        {tab === 'memory' && (
          <>
            <Text style={[ts.footnote, { color: t.inkSoft, marginTop: SPACING.md, lineHeight: (ts.footnote.lineHeight ?? 16) + 4 }]}>比你更记得你的事——这是小棘从相处里攒下的宝贝。</Text>
            {!!memoryStatus && <Text style={[ts.footnote, { color: t.inkSoft, marginTop: SPACING.sm }]}>{memoryStatus}</Text>}
            {serverMemories.length === 0 ? (
              <EmptyState emoji="🫙" text="这里会显示小棘从聊天中提取的原子记忆。聊过几次后再来看看。" />
            ) : (
              <Card style={{ paddingVertical: SPACING.xs, marginTop: SPACING.md }}>
                {serverMemories.map((mm, idx) => (
                  <View key={mm.id}>
                    <View style={styles.memRow}>
                      <Text style={styles.memEmoji}>💭</Text>
                      <View style={{ flex: 1 }}>
                        <Text style={[ts.subheadline, { color: t.ink, lineHeight: (ts.subheadline.lineHeight ?? 20) + 2 }]}>{mm.atoms?.map((atom) => atom.evidence).join('；') || mm.content}</Text>
                        <Text style={[ts.caption2, { color: t.inkTertiary, marginTop: 4 }]} numberOfLines={2}>原话：{mm.content}{mm.created_at ? ` · ${new Date(mm.created_at).toLocaleDateString()}` : ''}</Text>
                      </View>
                      <View style={{ gap: 5 }}>
                        <Chip label="现在变了" onPress={() => void memoryAction(mm, 'changed')} />
                        <Chip label="记错了" onPress={() => void memoryAction(mm, 'wrong')} />
                        <Chip label="忘掉" onPress={() => Alert.alert('忘掉这件事？', '这条原话及关联事实将不再用于回复。', [{ text: '取消', style: 'cancel' }, { text: '忘掉', style: 'destructive', onPress: () => void memoryAction(mm, 'forget') }])} />
                      </View>
                    </View>
                    {idx < serverMemories.length - 1 && <View style={[styles.rowSep, { backgroundColor: t.line, marginLeft: SPACING.lg + 30 + SPACING.md }]} />}
                  </View>
                ))}
              </Card>
            )}
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

/** 本地录音保存到设备，并调用本机小棘 ASR 生成可检索的文字记录。 */
function WhisperRecorder({ onRecorded }: { onRecorded: (voice: { durationSec: number; uri: string; transcript?: string }) => void }) {
  const t = useThemeTokens();
  const ts = useTextSet();
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const startedAtRef = useRef(0);
  const recordingRef = useRef(false);
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const mediaRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  useEffect(() => () => {
    recordingRef.current = false;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    if (mediaRef.current?.state === 'recording') mediaRef.current.stop();
  }, []);

  const start = async () => {
    if (recordingRef.current || busy) return;
    recordingRef.current = true;
    setError('');
    try {
      if (Platform.OS === 'web') {
        if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') throw new Error('此浏览器不支持录音，请使用新版 Chrome、Edge 或 Safari。');
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        if (!recordingRef.current) { stream.getTracks().forEach((track) => track.stop()); return; }
        streamRef.current = stream;
        const media = new MediaRecorder(stream);
        chunksRef.current = [];
        media.ondataavailable = (event) => { if (event.data.size) chunksRef.current.push(event.data); };
        mediaRef.current = media;
        media.start();
      } else {
        const permission = await AudioModule.requestRecordingPermissionsAsync();
        if (!permission.granted) throw new Error('需要允许麦克风权限才能录悄悄话。');
        await recorder.prepareToRecordAsync();
        if (!recordingRef.current) return;
        recorder.record();
      }
      startedAtRef.current = Date.now();
      setRecording(true);
    } catch (err) {
      recordingRef.current = false;
      setError(err instanceof Error ? err.message : '无法开始录音');
    }
  };

  const stop = async () => {
    if (!recordingRef.current) return;
    recordingRef.current = false;
    setRecording(false);
    const durationSec = Math.max(1, Math.round((Date.now() - startedAtRef.current) / 1000));
    setBusy(true);
    try {
      let blob: Blob;
      let sourceUri: string | undefined;
      if (Platform.OS === 'web') {
        const media = mediaRef.current;
        if (!media) throw new Error('没有找到录音设备');
        blob = await new Promise<Blob>((resolve, reject) => {
          media.onstop = () => resolve(new Blob(chunksRef.current, { type: media.mimeType || 'audio/webm' }));
          media.onerror = () => reject(new Error('浏览器录音失败，请重试。'));
          media.stop();
        });
        streamRef.current?.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        mediaRef.current = null;
      } else {
        await recorder.stop();
        if (!recorder.uri) throw new Error('没有生成录音文件，请再试一次。');
        sourceUri = recorder.uri;
        blob = await (await fetch(recorder.uri)).blob();
      }
      if (!blob.size) throw new Error('这段录音是空的，再说一次吧。');
      const uri = await saveVoiceAudio(blob, sourceUri);
      try {
        const result = await transcribeAudio(blob, blob.type || (Platform.OS === 'web' ? 'audio/webm' : 'audio/mp4'));
        onRecorded({ durationSec, uri, transcript: result.text.trim() || undefined });
        setError(result.text.trim() ? '' : '录音已保存，但小棘没有听清楚文字。');
      } catch (transcriptionError) {
        onRecorded({ durationSec, uri });
        setError(`录音已保存在设备，语音转写暂不可用：${transcriptionError instanceof Error ? transcriptionError.message : '请稍后重试'}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : '录音保存失败');
    } finally { setBusy(false); }
  };

  return (
    <Pressable
      onPressIn={() => void start()}
      onPressOut={() => void stop()}
      disabled={busy}
      style={({ pressed }) => [
        styles.recBtn,
        { backgroundColor: pressed ? t.berry : t.surface, borderColor: pressed ? t.berry : t.line },
      ]}
    >
      <Text style={[ts.callout, { color: recording ? t.onAccent : t.ink, fontWeight: '600' }]}>
        {busy ? '正在保存并识别…' : recording ? '🔴 正在录音…松开保存' : '🎙 按住说悄悄话'}
      </Text>
      {!!error && <Text style={[ts.caption2, { color: t.berry, marginTop: 8, paddingHorizontal: SPACING.md }]}>{error}</Text>}
      {recording && (
        <View style={styles.waveRowCenter}>
          {[10, 18, 26, 14, 22, 30, 16, 24, 12].map((h, i) => (
            <BreathingWave key={i} height={h} delay={i * 90} color={t.onAccent} />
          ))}
        </View>
      )}
    </Pressable>
  );
}

function BreathingWave({ height, delay, color }: { height: number; delay: number; color: string }) {
  const anim = useRef(new Animated.Value(height)).current;
  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(anim, { toValue: height * 0.4, duration: 320, easing: Easing.inOut(Easing.sin), useNativeDriver: false }),
        Animated.timing(anim, { toValue: height, duration: 320, easing: Easing.inOut(Easing.sin), useNativeDriver: false }),
      ]),
    );
    const timeout = setTimeout(() => loop.start(), delay);
    return () => {
      clearTimeout(timeout);
      loop.stop();
    };
  }, [anim, delay, height]);
  return <Animated.View style={{ width: 4, borderRadius: 2, backgroundColor: color, height: anim, marginHorizontal: 2 }} />;
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  body: { padding: SPACING.lg },
  wideBody: { maxWidth: 640, width: '100%', alignSelf: 'center' },
  headRow: { flexDirection: 'row', alignItems: 'center', paddingTop: SPACING.sm, gap: SPACING.md },
  calHead: { flexDirection: 'row', marginBottom: 6 },
  calGrid: { flexDirection: 'row', flexWrap: 'wrap' },
  calCell: { width: '14.28%', aspectRatio: 1, alignItems: 'center', justifyContent: 'center' },
  calDay: { width: 32, height: 32, borderRadius: 16, alignItems: 'center', justifyContent: 'center' },
  calMood: { fontSize: 9, position: 'absolute', bottom: -1, right: -2 },
  diaryRow: { flexDirection: 'row', alignItems: 'center', minHeight: 60, paddingVertical: 10, gap: SPACING.md },
  diaryEmoji: { fontSize: 24 },
  sticker: { fontSize: 20 },
  delBtn: { width: 30, height: 30, borderRadius: 15, alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(128,128,128,0.15)' },
  rowSep: { height: StyleSheet.hairlineWidth },
  privacyBar: { flexDirection: 'row', alignItems: 'center', borderRadius: RADIUS.control, paddingHorizontal: SPACING.md, paddingVertical: 9, marginTop: SPACING.md },
  recBtn: { borderRadius: RADIUS.card, borderWidth: StyleSheet.hairlineWidth, paddingVertical: 28, alignItems: 'center', marginTop: SPACING.md },
  waveRowCenter: { flexDirection: 'row', alignItems: 'center', marginTop: SPACING.md, height: 32 },
  voiceRow: { flexDirection: 'row', alignItems: 'center', minHeight: 60, paddingVertical: 10, gap: SPACING.md },
  playBtn: { width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center' },
  waveRow: { flexDirection: 'row', alignItems: 'center', marginTop: 6, height: 18 },
  waveBar: { width: 3, borderRadius: 2, marginHorizontal: 1.5 },
  memRow: { flexDirection: 'row', alignItems: 'center', minHeight: 56, paddingVertical: 10, gap: SPACING.md },
  memEmoji: { fontSize: 22 },
});
