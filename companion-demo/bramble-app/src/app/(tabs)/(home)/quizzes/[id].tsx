// 趣味问卷答题 + 结果页：进度条 / 逐题作答 / 维度条 / 趣味解读 / 复制分享
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import * as Clipboard from 'expo-clipboard';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { Card, EmptyState, GlowBackdrop, PageHeader, PrimaryButton, useTextSet, useThemeTokens } from '@/components/ui';
import { useLayoutMetrics } from '@/hooks/useLayoutMetrics';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { QUIZ_DISCLAIMER, quizById, resultOf, scoreQuiz, shareText } from '@/data/quizzes';
import type { QuizOutcome } from '@/data/quizzes';
import { RADIUS, SPACING } from '@/theme';

type Phase = 'intro' | 'running' | 'done';

const LETTERS = ['A', 'B', 'C', 'D', 'E'];

export default function QuizPlayScreen() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const m = useLayoutMetrics();
  const tabBarSpace = useTabBarSpace();
  const { id } = useLocalSearchParams<{ id: string }>();
  const { appVersion, quizResults, saveQuizResult } = useAppState();

  // 青少年版拿不到「亲密 & 关系」套：直接当不存在处理
  const def = useMemo(() => {
    const q = quizById(String(id ?? ''));
    if (!q || (appVersion === 'teen' && !q.teenVisible)) return undefined;
    return q;
  }, [id, appVersion]);

  const [phase, setPhase] = useState<Phase>('intro');
  const [qIndex, setQIndex] = useState(0);
  const [answers, setAnswers] = useState<number[]>([]);
  const [outcome, setOutcome] = useState<QuizOutcome | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  // 自动跳题期间上锁：防止连点两次选项导致跳过一题
  const lockRef = useRef(false);

  useEffect(() => () => { if (timerRef.current) clearTimeout(timerRef.current); }, []);

  if (!def) {
    return (
      <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
        <View style={styles.pad}>
          <PageHeader title="心灵测评馆" onBack={() => router.back()} />
        </View>
        <EmptyState emoji="🫥" text="这套问卷在当前版本里不可用" action={<PrimaryButton label="返回测评馆" onPress={() => router.back()} />} />
      </SafeAreaView>
    );
  }

  const total = def.questions.length;
  const question = def.questions[qIndex];
  const options = def.mode === 'count' ? question.options ?? [] : def.scales;
  const picked = answers[qIndex] ?? -1;
  const prev = quizResults[def.id];

  const restart = () => {
    if (timerRef.current) clearTimeout(timerRef.current);
    lockRef.current = false;
    setAnswers(def.questions.map(() => -1));
    setQIndex(0);
    setOutcome(null);
    setPhase('running');
  };

  /** 返回上一题：先取消待触发的自动跳题，避免和计时器抢状态 */
  const goBack = () => {
    if (timerRef.current) clearTimeout(timerRef.current);
    lockRef.current = false;
    if (qIndex > 0) setQIndex((i) => i - 1);
    else router.back();
  };

  const finish = (filled: number[]) => {
    const result = scoreQuiz(def, filled);
    const r = resultOf(def, result.resultKey);
    setOutcome(result);
    setPhase('done');
    saveQuizResult({
      quizId: def.id,
      resultKey: result.resultKey,
      resultLabel: r?.label ?? '',
      resultEmoji: r?.emoji ?? def.emoji,
      comboTitle: result.comboTitle,
      dims: result.dims.map((d) => ({ id: d.id, pct: d.pct, label: d.label })),
      completedAt: Date.now(),
    });
  };

  const pick = (optIndex: number) => {
    if (lockRef.current) return;
    lockRef.current = true;
    const next = def.questions.map((_, i) => answers[i] ?? -1);
    next[qIndex] = optIndex;
    setAnswers(next);
    timerRef.current = setTimeout(() => {
      lockRef.current = false;
      if (qIndex + 1 >= total) finish(next);
      else setQIndex((i) => i + 1);
    }, 240);
  };

  const copyResult = async () => {
    if (!outcome) return;
    try {
      await Clipboard.setStringAsync(shareText(def, outcome));
      Alert.alert('已复制', '结果文本已复制，去发给朋友一起对照吧～');
    } catch (e) {
      console.warn('[clipboard] 复制失败', e);
      Alert.alert('提示', '复制失败，可以手动截图分享');
    }
  };

  const result = outcome ? resultOf(def, outcome.resultKey) : undefined;

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <GlowBackdrop />
      <View style={styles.pad}>
        <PageHeader
          title={def.title}
          onBack={() => (phase === 'running' ? goBack() : router.back())}
          right={phase === 'running' ? <Text style={[ts.caption, { color: t.inkTertiary }]}>{qIndex + 1}/{total}</Text> : undefined}
        />
      </View>

      <ScrollView
        contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }, m.isWide && styles.wideBody]}
        showsVerticalScrollIndicator={false}
      >
        {/* ── 导语页 ── */}
        {phase === 'intro' && (
          <View>
            <Card style={styles.introCard}>
              <View style={[styles.bigEmoji, { backgroundColor: def.color }]}>
                <Text style={{ fontSize: 40 }}>{def.emoji}</Text>
              </View>
              <Text style={[ts.caption, { color: def.color, fontWeight: '700', marginTop: SPACING.md }]}>{def.theme}</Text>
              <Text style={[ts.title2, { color: t.ink, marginTop: 4 }]}>《{def.title}》</Text>
              <Text style={[ts.body, { color: t.inkSoft, marginTop: SPACING.md, lineHeight: (ts.body.lineHeight ?? 22) + 5 }]}>
                {def.intro}
              </Text>
              <View style={[styles.metaRow, { backgroundColor: t.surfaceAlt }]}>
                <Text style={[ts.caption, { color: t.inkSoft }]}>{def.basis}</Text>
                <Text style={[ts.caption, { color: t.inkSoft }]}>{total} 题 · 约 {def.minutes} 分钟</Text>
              </View>
            </Card>

            {prev && (
              <Card style={{ marginTop: SPACING.md }}>
                <Text style={[ts.caption, { color: t.inkTertiary }]}>上次结果</Text>
                <Text style={[ts.headline, { color: t.ink, marginTop: 4 }]}>
                  {prev.resultEmoji} {prev.comboTitle || prev.resultLabel}
                </Text>
              </Card>
            )}

            <Card style={[styles.noticeCard, { backgroundColor: t.surfaceAlt }]}>
              <Text style={[ts.footnote, { color: t.inkSoft, lineHeight: (ts.footnote.lineHeight ?? 18) + 4 }]}>{QUIZ_DISCLAIMER}</Text>
            </Card>

            <PrimaryButton label={prev ? '再测一次' : '开始测评'} onPress={restart} color={def.color} style={{ marginTop: SPACING.lg }} />
          </View>
        )}

        {/* ── 答题页 ── */}
        {phase === 'running' && (
          <View>
            <View style={[styles.track, { backgroundColor: t.surfaceAlt }]}>
              <View style={[styles.fill, { width: `${((qIndex + (picked >= 0 ? 1 : 0)) / total) * 100}%`, backgroundColor: def.color }]} />
            </View>
            <Text style={[ts.caption, { color: t.inkTertiary, marginTop: SPACING.sm }]}>
              第 {qIndex + 1} / {total} 题 · 凭第一感觉选，不用反复琢磨
            </Text>

            <Card style={{ marginTop: SPACING.md }}>
              <Text style={[ts.title3, { color: t.ink, lineHeight: (ts.title3.lineHeight ?? 25) + 4 }]}>{question.text}</Text>
              <View style={{ marginTop: SPACING.lg, gap: SPACING.sm }}>
                {options.map((opt, i) => {
                  const active = picked === i;
                  return (
                    <Pressable
                      key={`${def.id}-${qIndex}-${i}`}
                      onPress={() => pick(i)}
                      style={({ pressed }) => [
                        styles.optRow,
                        { borderColor: active ? def.color : t.line, backgroundColor: active ? t.surfaceAlt : t.surface },
                        pressed && { opacity: 0.85 },
                      ]}
                    >
                      <View style={[styles.optLetter, { backgroundColor: active ? def.color : t.surfaceAlt }]}>
                        <Text style={[ts.caption, { color: active ? '#FFFDF6' : t.inkSoft, fontWeight: '700' }]}>{LETTERS[i]}</Text>
                      </View>
                      <Text style={[ts.body, { color: t.ink, flex: 1 }]}>{opt.label}</Text>
                    </Pressable>
                  );
                })}
              </View>
            </Card>

            {qIndex > 0 && (
              <PrimaryButton label="← 上一题" variant="plain" onPress={goBack} style={{ marginTop: SPACING.sm }} />
            )}
          </View>
        )}

        {/* ── 结果页 ── */}
        {phase === 'done' && outcome && (
          <View>
            <Card style={styles.resultCard}>
              <View style={[styles.bigEmoji, { backgroundColor: def.color }]}>
                <Text style={{ fontSize: 40 }}>{def.mode === 'dimension' ? def.emoji : result?.emoji ?? def.emoji}</Text>
              </View>
              <Text style={[ts.caption, { color: def.color, fontWeight: '700', marginTop: SPACING.md }]}>{def.theme} · 测评完成</Text>
              <Text style={[ts.title2, { color: t.ink, marginTop: 6, textAlign: 'center' }]}>
                {def.mode === 'dimension' ? outcome.comboTitle : result?.label ?? '—'}
              </Text>
              {def.mode !== 'dimension' && result && (
                <Text style={[ts.body, { color: t.inkSoft, marginTop: SPACING.md, textAlign: 'center', lineHeight: (ts.body.lineHeight ?? 22) + 5 }]}>
                  {result.desc}
                </Text>
              )}
            </Card>

            {/* 小棘的建议 */}
            {result?.tip && (
              <Card style={[styles.tipCard, { borderColor: def.color }]}>
                <Text style={[ts.caption, { color: def.color, fontWeight: '700' }]}>🦔 小棘的小建议</Text>
                <Text style={[ts.subheadline, { color: t.ink, marginTop: 6, lineHeight: (ts.subheadline.lineHeight ?? 20) + 4 }]}>{result.tip}</Text>
              </Card>
            )}

            {/* 维度明细 */}
            {outcome.dims.length > 0 && (
              <Card style={{ marginTop: SPACING.md }}>
                <Text style={[ts.headline, { color: t.ink, marginBottom: SPACING.md }]}>你的维度分布</Text>
                {outcome.dims.map((d) => (
                  <View key={d.id} style={styles.dimBlock}>
                    <View style={styles.dimHead}>
                      <Text style={[ts.subheadline, { color: t.ink, fontWeight: '600' }]}>{d.emoji} {d.name}</Text>
                      <View style={[styles.dimTag, { backgroundColor: def.color }]}>
                        <Text style={[ts.caption2, { color: '#FFFDF6', fontWeight: '700' }]}>{d.label}</Text>
                      </View>
                    </View>
                    <View style={[styles.track, { backgroundColor: t.surfaceAlt, marginTop: 6 }]}>
                      <View style={[styles.fill, { width: `${Math.max(4, Math.round(d.pct * 100))}%`, backgroundColor: def.color }]} />
                    </View>
                    <Text style={[ts.caption, { color: t.inkTertiary, marginTop: 5, lineHeight: (ts.caption.lineHeight ?? 16) + 3 }]}>
                      {def.mode === 'dimension' ? d.labelDesc : `偏向 ${Math.round(d.pct * 100)}%`}
                    </Text>
                  </View>
                ))}
              </Card>
            )}

            {/* 迷你彩蛋：票数分布 */}
            {def.mode === 'count' && outcome.counts.length > 0 && (
              <Card style={{ marginTop: SPACING.md }}>
                <Text style={[ts.headline, { color: t.ink, marginBottom: SPACING.md }]}>票数分布</Text>
                {outcome.counts.map((c) => {
                  const r = resultOf(def, c.key);
                  return (
                    <View key={c.key} style={styles.dimBlock}>
                      <View style={styles.dimHead}>
                        <Text style={[ts.subheadline, { color: t.ink, fontWeight: '600' }]}>{r?.emoji} {r?.label}</Text>
                        <Text style={[ts.caption, { color: t.inkSoft }]}>{c.n} 票</Text>
                      </View>
                      <View style={[styles.track, { backgroundColor: t.surfaceAlt, marginTop: 6 }]}>
                        <View style={[styles.fill, { width: `${(c.n / total) * 100}%`, backgroundColor: def.color }]} />
                      </View>
                    </View>
                  );
                })}
              </Card>
            )}

            {def.note && (
              <Text style={[ts.footnote, { color: t.inkSoft, marginTop: SPACING.md, lineHeight: (ts.footnote.lineHeight ?? 18) + 4, paddingHorizontal: SPACING.xs }]}>
                💡 {def.note}
              </Text>
            )}

            <Card style={[styles.noticeCard, { backgroundColor: t.surfaceAlt }]}>
              <Text style={[ts.footnote, { color: t.inkSoft, lineHeight: (ts.footnote.lineHeight ?? 18) + 4 }]}>{QUIZ_DISCLAIMER}</Text>
            </Card>

            <PrimaryButton label="📋 复制结果发给朋友" onPress={copyResult} color={def.color} style={{ marginTop: SPACING.lg }} />
            <PrimaryButton label="再测一次" variant="bordered" onPress={restart} style={{ marginTop: SPACING.sm }} />
            <PrimaryButton label="返回测评馆" variant="plain" onPress={() => router.replace('/(tabs)/(home)/quizzes')} style={{ marginTop: SPACING.xs }} />
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  body: { padding: SPACING.lg, paddingTop: SPACING.xs },
  wideBody: { maxWidth: 640, width: '100%', alignSelf: 'center' },
  introCard: { alignItems: 'center' },
  bigEmoji: { width: 84, height: 84, borderRadius: RADIUS.card, alignItems: 'center', justifyContent: 'center' },
  metaRow: { alignSelf: 'stretch', borderRadius: RADIUS.control, padding: SPACING.md, marginTop: SPACING.lg, gap: 4, alignItems: 'center' },
  noticeCard: { borderRadius: RADIUS.control, padding: SPACING.md, marginTop: SPACING.md },
  track: { height: 6, borderRadius: 3, overflow: 'hidden' },
  fill: { height: '100%', borderRadius: 3 },
  optRow: { flexDirection: 'row', alignItems: 'center', gap: SPACING.md, borderRadius: RADIUS.control, borderWidth: 1.5, minHeight: 54, paddingHorizontal: SPACING.md, paddingVertical: SPACING.sm },
  optLetter: { width: 26, height: 26, borderRadius: 13, alignItems: 'center', justifyContent: 'center' },
  resultCard: { alignItems: 'center', paddingVertical: SPACING.xxl },
  tipCard: { marginTop: SPACING.md, borderWidth: 1.5, borderRadius: RADIUS.card, padding: SPACING.lg },
  dimBlock: { marginBottom: SPACING.lg },
  dimHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: SPACING.sm },
  dimTag: { paddingHorizontal: 9, paddingVertical: 3, borderRadius: 8 },
});
