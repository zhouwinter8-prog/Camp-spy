// 心灵测评馆：5 套趣味问卷的入口列表（青少年版自动隐藏「亲密 & 关系」套）
import React, { useMemo } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { Card, GlowBackdrop, PageHeader, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useLayoutMetrics } from '@/hooks/useLayoutMetrics';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { QUIZ_DISCLAIMER, visibleQuizzes } from '@/data/quizzes';
import { RADIUS, SPACING } from '@/theme';

function shortDate(ts: number): string {
  const d = new Date(ts);
  return `${d.getMonth() + 1} 月 ${d.getDate()} 日`;
}

export default function QuizHallIndex() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { appVersion, quizResults } = useAppState();
  const m = useLayoutMetrics();
  const tabBarSpace = useTabBarSpace();

  const quizzes = useMemo(() => visibleQuizzes(appVersion), [appVersion]);
  const doneCount = quizzes.filter((q) => quizResults[q.id]).length;

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <GlowBackdrop />
      <View style={styles.pad}>
        <PageHeader title="心灵测评馆" onBack={() => router.back()} />
      </View>
      <ScrollView
        contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }, m.isWide && styles.wideBody]}
        showsVerticalScrollIndicator={false}
      >
        {/* 免责说明：有依据，但只供趣味探索 */}
        <Card style={[styles.disclaimer, { backgroundColor: t.surfaceAlt }]}>
          <Text style={[ts.footnote, { color: t.inkSoft, lineHeight: (ts.footnote.lineHeight ?? 18) + 4 }]}>
            🫧 {QUIZ_DISCLAIMER}
          </Text>
        </Card>

        <SectionTitle
          title="选一套开始"
          right={<Text style={[ts.caption, { color: t.inkTertiary }]}>已测 {doneCount} / {quizzes.length} 套</Text>}
        />

        {quizzes.map((q) => {
          const last = quizResults[q.id];
          return (
            <Card key={q.id} style={styles.quizCard} onPress={() => router.push(`/(tabs)/(home)/quizzes/${q.id}`)}>
              <View style={styles.topRow}>
                <View style={[styles.emojiBox, { backgroundColor: q.color }]}>
                  <Text style={styles.emoji}>{q.emoji}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <View style={[styles.themeTag, { backgroundColor: t.surfaceAlt }]}>
                    <Text style={[ts.caption2, { color: q.color, fontWeight: '700' }]}>{q.theme}</Text>
                  </View>
                  <Text style={[ts.title3, { color: t.ink, marginTop: 4 }]} numberOfLines={1}>《{q.title}》</Text>
                </View>
              </View>

              <Text style={[ts.footnote, { color: t.inkSoft, marginTop: SPACING.md, lineHeight: (ts.footnote.lineHeight ?? 18) + 4 }]} numberOfLines={2}>
                {q.intro}
              </Text>

              <Text style={[ts.caption, { color: t.inkTertiary, marginTop: SPACING.sm }]}>
                {q.basis} · {q.questions.length} 题 · 约 {q.minutes} 分钟
              </Text>

              {last ? (
                <View style={[styles.lastRow, { borderColor: t.line }]}>
                  <Text style={styles.lastEmoji}>{last.resultEmoji || '🪞'}</Text>
                  <View style={{ flex: 1 }}>
                    <Text style={[ts.caption, { color: t.inkTertiary }]}>上次结果 · {shortDate(last.completedAt)}</Text>
                    <Text style={[ts.subheadline, { color: t.ink, fontWeight: '600', marginTop: 1 }]} numberOfLines={1}>
                      {last.comboTitle || last.resultLabel}
                    </Text>
                  </View>
                  <Text style={[ts.caption, { color: t.accentDeep, fontWeight: '600' }]}>再测一次 →</Text>
                </View>
              ) : (
                <Pressable
                  onPress={() => router.push(`/(tabs)/(home)/quizzes/${q.id}`)}
                  hitSlop={6}
                  style={({ pressed }) => [styles.startBtn, { backgroundColor: q.color }, pressed && { opacity: 0.8 }]}
                >
                  <Text style={[ts.callout, { color: '#FFFDF6', fontWeight: '600' }]}>开始测评 →</Text>
                </Pressable>
              )}
            </Card>
          );
        })}

        {/* 玩法提示 */}
        <SectionTitle title="可以怎么玩" />
        <Card>
          {[
            { emoji: '🚶', title: '单人闯关', desc: '一套一套解锁自己的星球、旅人、信号塔、工具箱' },
            { emoji: '👥', title: '双人互动', desc: '和伴侣或好友一起测，互相看对方的结果对照聊天' },
            { emoji: '🎪', title: '小组局', desc: '所有人做完性格星球，互相认领星球，看大家的组合' },
          ].map((p, i) => (
            <View key={p.title} style={[styles.playRow, i > 0 && { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: t.line }]}>
              <Text style={styles.playEmoji}>{p.emoji}</Text>
              <View style={{ flex: 1 }}>
                <Text style={[ts.subheadline, { color: t.ink, fontWeight: '600' }]}>{p.title}</Text>
                <Text style={[ts.caption, { color: t.inkSoft, marginTop: 2 }]}>{p.desc}</Text>
              </View>
            </View>
          ))}
        </Card>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  body: { padding: SPACING.lg, paddingTop: SPACING.xs },
  wideBody: { maxWidth: 640, width: '100%', alignSelf: 'center' },
  disclaimer: { padding: SPACING.md, borderRadius: RADIUS.control },
  quizCard: { marginBottom: SPACING.md },
  topRow: { flexDirection: 'row', alignItems: 'flex-start', gap: SPACING.md },
  emojiBox: { width: 52, height: 52, borderRadius: RADIUS.control, alignItems: 'center', justifyContent: 'center' },
  emoji: { fontSize: 26 },
  themeTag: { alignSelf: 'flex-start', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 8 },
  lastRow: { flexDirection: 'row', alignItems: 'center', gap: SPACING.sm, marginTop: SPACING.md, paddingTop: SPACING.md, borderTopWidth: StyleSheet.hairlineWidth },
  lastEmoji: { fontSize: 24 },
  startBtn: { minHeight: 46, borderRadius: RADIUS.control, alignItems: 'center', justifyContent: 'center', marginTop: SPACING.md },
  playRow: { flexDirection: 'row', alignItems: 'center', gap: SPACING.md, paddingVertical: SPACING.md },
  playEmoji: { fontSize: 22 },
});
