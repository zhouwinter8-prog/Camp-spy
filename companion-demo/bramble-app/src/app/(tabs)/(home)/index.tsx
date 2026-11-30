// 首页：问候区 / 今日状态卡 / 小木屋 / 发现自我 / 心灵测评馆
import React, { useMemo, useState } from 'react';
import { Image, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { BreathingDot, Card, Chip, GlowBackdrop, LargeTitleHeader, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useLayoutMetrics } from '@/hooks/useLayoutMetrics';
import { MoodQuickPicker } from '@/components/MoodQuickPicker';
import AccountMenu from '@/components/AccountMenu';
import { dailyQuote } from '@/services/agentEngine';
import { IMAGES, moodOf } from '@/theme';
import { RADIUS, SPACING } from '@/theme';
import { OUTFITS } from '@/data/static';
import { visibleQuizzes } from '@/data/quizzes';

const GAMES = [
  { id: 'breathe', emoji: '🫧', name: '3-4 呼吸练习', desc: '三秒进，四秒出' },
  { id: 'emotion', emoji: '🎭', name: '情绪词猜猜', desc: '给场景找心情' },
  { id: 'quiz', emoji: '🪞', name: '性格小测', desc: '你是哪一型？' },
];

/** 列表行尾雪佛龙：窄占位不挤压左侧文字，避免描述被挤断行 */
function RowChevron() {
  const t = useThemeTokens();
  return <Text style={{ fontSize: 22, lineHeight: 24, color: t.inkTertiary, fontWeight: '600' }}>›</Text>;
}

export default function HomeIndex() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { appVersion, streak, todayMood, markTodayMood, profile, worn, diaries, quizResults } = useAppState();
  const m = useLayoutMetrics();
  const [pickerOpen, setPickerOpen] = useState(false);

  const daySeed = new Date().getDate();
  const quote = useMemo(() => dailyQuote('gentle', daySeed), [daySeed]);

  const monthCount = useMemo(
    () => diaries.filter((d) => d.date.slice(0, 7) === new Date().toISOString().slice(0, 7)).length,
    [diaries],
  );

  const wornItems = Object.values(worn).filter(Boolean) as string[];

  const quizzes = useMemo(() => visibleQuizzes(appVersion), [appVersion]);
  const quizDoneCount = quizzes.filter((q) => quizResults[q.id]).length;
  const lastQuiz = useMemo(() => {
    const done = quizzes.map((q) => quizResults[q.id]).filter(Boolean);
    if (done.length === 0) return null;
    return done.reduce((a, b) => (a.completedAt >= b.completedAt ? a : b));
  }, [quizzes, quizResults]);

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <GlowBackdrop />
      {/* NativeTabs 自动调整首个 ScrollView 的安全区，内容可从原生玻璃标签栏下方滚过 */}
      <ScrollView
        contentContainerStyle={[styles.body, { paddingBottom: SPACING.xl }, m.isWide && styles.wideBody]}
        showsVerticalScrollIndicator={false}
      >
        {/* 顶部 large-title */}
        <LargeTitleHeader
          title={appVersion === 'teen' ? '今天也一起加油呀' : '欢迎回到暮林'}
          subtitle={`${profile.nickname} · 布兰博森林，今日晴间多云 🍃`}
          right={<AccountMenu />}
        />

        {/* 今日状态卡 */}
        <Card style={{ marginTop: SPACING.md }}>
          <View style={styles.statusRow}>
            <BreathingDot size={10} color={t.berry} />
            <Text style={[ts.caption, { color: t.inkTertiary, marginLeft: 6, fontWeight: '600', letterSpacing: 1 }]}>今日状态</Text>
          </View>
          <View style={styles.statusGrid}>
            <View style={styles.statusCell}>
              <View style={styles.statusValue}>
                <Text style={[ts.title2, { color: t.accentDeep }]}>{streak.days}</Text>
              </View>
              <Text style={[ts.caption2, { color: t.inkSoft, marginTop: 2 }]}>连续陪伴（天）</Text>
            </View>
            <View style={[styles.statusDivider, { backgroundColor: t.line }]} />
            <View style={styles.statusCell}>
              <View style={styles.statusValue}>
                <Text style={[ts.title2, { color: t.accentDeep }]}>{monthCount}/10</Text>
              </View>
              <Text style={[ts.caption2, { color: t.inkSoft, marginTop: 2 }]}>本月日记</Text>
            </View>
            <View style={[styles.statusDivider, { backgroundColor: t.line }]} />
            <View style={styles.statusCell}>
              <View style={styles.statusValue}>
                <Text style={[ts.title2, { color: t.accentDeep }]}>{todayMood ? moodOf(todayMood).emoji : '—'}</Text>
              </View>
              <Text style={[ts.caption2, { color: t.inkSoft, marginTop: 2 }]}>{todayMood ? `今天${moodOf(todayMood).label}` : '还没记心情'}</Text>
            </View>
          </View>
          <View style={[styles.quoteBox, { backgroundColor: t.surfaceAlt }]}>
            <Text style={[ts.footnote, { color: t.ink, fontStyle: 'italic', lineHeight: (ts.footnote.lineHeight ?? 16) + 4 }]}>“{quote}” —— 小棘的今日一句话</Text>
          </View>
          <Pressable
            onPress={() => setPickerOpen(true)}
            style={({ pressed }) => [styles.recordBtn, { backgroundColor: t.accentDeep }, pressed && { opacity: 0.8 }]}
          >
            <Text style={[ts.callout, { color: t.onAccent, fontWeight: '600' }]}>✏️ 记一笔今天的心情</Text>
          </Pressable>
        </Card>

        {/* 我的小木屋：图在上、信息在下，两段式不叠压 */}
        <SectionTitle title="我的小木屋" right={<Chip label="换装间" onPress={() => router.push('/(tabs)/(home)/wardrobe')} />} />
        <Card style={{ padding: 0, overflow: 'hidden' }} onPress={() => router.push('/(tabs)/(home)/wardrobe')}>
          <Image source={{ uri: IMAGES.cabin }} style={styles.cabinImg} resizeMode="cover" />
          <View style={styles.cabinFooter}>
            <View style={[styles.hedgehog, { backgroundColor: t.surfaceAlt }]}>
              <BreathingDot size={40} color={t.accent} />
              <Text style={styles.hedgehogEmoji}>🦔</Text>
            </View>
            <View style={{ flex: 1 }}>
              <Text style={[ts.headline, { color: t.ink }]} numberOfLines={1}>小棘正在小木屋里发呆</Text>
              <Text style={[ts.footnote, { color: t.inkSoft, marginTop: 2 }]} numberOfLines={2}>
                {wornItems.length > 0
                  ? `佩戴中：${wornItems.map((id) => OUTFITS.find((o) => o.id === id)?.name ?? '').join(' · ')}`
                  : '还没有佩戴配饰，去换装间看看吧'}
              </Text>
            </View>
            <RowChevron />
          </View>
        </Card>

        {/* 发现自我 */}        <SectionTitle title="发现自我" right={<Text style={[ts.caption, { color: t.inkTertiary }]}>每天一个小任务</Text>} />
        <View style={styles.gameGrid}>
          {GAMES.map((g) => (
            <Card key={g.id} style={[styles.gameCard, m.isWide && styles.gameCardWide]} onPress={() => router.push(`/(tabs)/(home)/games/${g.id}`)}>
              <View style={[styles.gameEmojiWrap, { backgroundColor: t.surfaceAlt }]}>
                <Text style={styles.gameEmoji}>{g.emoji}</Text>
              </View>
              <Text style={[ts.subheadline, { color: t.ink, fontWeight: '600' }]} numberOfLines={1}>{g.name}</Text>
              <Text style={[ts.caption, { color: t.inkSoft, marginTop: 2, marginBottom: SPACING.sm }]} numberOfLines={1}>{g.desc}</Text>
              <Text style={[ts.caption, { color: t.accentDeep, fontWeight: '600' }]}>去完成 →</Text>
            </Card>
          ))}
        </View>

        {/* 心灵测评馆：趣味问卷入口 */}
        <SectionTitle
          title="心灵测评馆"
          right={<Chip label={`已测 ${quizDoneCount}/${quizzes.length}`} selected={quizDoneCount > 0} onPress={() => router.push('/(tabs)/(home)/quizzes')} />}
        />
        <Card onPress={() => router.push('/(tabs)/(home)/quizzes')}>
          <View style={styles.quizEntryRow}>
            <View style={[styles.quizEntryEmoji, { backgroundColor: '#8A6E8F' }]}>
              <Text style={{ fontSize: 24 }}>🔮</Text>
            </View>
            <View style={{ flex: 1 }}>
              <Text style={[ts.headline, { color: t.ink }]}>趣味心理小测</Text>
              <Text style={[ts.footnote, { color: t.inkSoft, marginTop: 2, lineHeight: (ts.footnote.lineHeight ?? 18) + 3 }]} numberOfLines={2}>
                {lastQuiz
                  ? `上次：${lastQuiz.resultEmoji} ${lastQuiz.comboTitle || lastQuiz.resultLabel}`
                  : '内在星球 · 旅人 · 情绪工具箱，像小游戏一样认识自己'}
              </Text>
            </View>
            <RowChevron />
          </View>
          <Text style={[ts.caption2, { color: t.inkTertiary, marginTop: SPACING.sm }]}>有心理学量表打底，仅供趣味探索，不是临床诊断</Text>
        </Card>

      </ScrollView>

      <MoodQuickPicker
        visible={pickerOpen}
        onClose={() => setPickerOpen(false)}
        onPick={(mood) => {
          markTodayMood(mood);
          setPickerOpen(false);
        }}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  body: { padding: SPACING.lg },
  wideBody: { maxWidth: 640, width: '100%', alignSelf: 'center' },
  statusRow: { flexDirection: 'row', alignItems: 'center' },
  statusGrid: { flexDirection: 'row', alignItems: 'center', marginVertical: SPACING.md },
  statusCell: { flex: 1, alignItems: 'center' },
  // 数值区固定高度、底部对齐：数字与 emoji 混排时基线一致
  statusValue: { height: 30, justifyContent: 'flex-end' },
  statusDivider: { width: StyleSheet.hairlineWidth, height: 34 },
  quoteBox: { borderRadius: RADIUS.control, padding: SPACING.md, marginBottom: SPACING.md },
  recordBtn: { minHeight: 48, borderRadius: RADIUS.control, alignItems: 'center', justifyContent: 'center' },
  cabinImg: { width: '100%', height: 150 },
  cabinFooter: { flexDirection: 'row', alignItems: 'center', padding: SPACING.md, gap: SPACING.md },
  hedgehog: { width: 56, height: 56, borderRadius: 28, alignItems: 'center', justifyContent: 'center' },
  hedgehogEmoji: { position: 'absolute', fontSize: 28 },
  gameGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.md },
  gameCard: { width: '47.8%', alignItems: 'flex-start' },
  gameCardWide: { width: '30.4%' },
  gameEmojiWrap: { width: 44, height: 44, borderRadius: RADIUS.control, alignItems: 'center', justifyContent: 'center', marginBottom: SPACING.sm },
  gameEmoji: { fontSize: 22 },
  quizEntryRow: { flexDirection: 'row', alignItems: 'center', gap: SPACING.md },
  quizEntryEmoji: { width: 48, height: 48, borderRadius: RADIUS.control, alignItems: 'center', justifyContent: 'center' },
});
