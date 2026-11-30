// 我的档案：近30天心情曲线 + 情绪词云 + 解锁历史
import React, { useMemo } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { Card, ListCell, PageHeader, SectionTitle, Sparkline, useTextSet, useThemeTokens } from '@/components/ui';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { BADGES } from '@/data/static';
import { MOODS, RADIUS, SPACING, moodOf } from '@/theme';
import type { MoodKey } from '@/types';

const MOOD_SCORE: Record<MoodKey, number> = { happy: 5, curious: 4, calm: 3, tired: 2, sad: 1.5, angry: 1 };

export default function ProfilePage() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { diaries, badges, streak } = useAppState();
  const tabBarSpace = useTabBarSpace();

  // 近 30 天序列
  const series = useMemo(() => {
    const byDate = new Map<string, MoodKey>();
    diaries.forEach((d) => byDate.set(d.date, d.mood));
    const out: number[] = [];
    const today = new Date();
    for (let i = 29; i >= 0; i--) {
      const dt = new Date(today.getTime() - i * 86400000);
      const key = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}-${String(dt.getDate()).padStart(2, '0')}`;
      const m = byDate.get(key);
      out.push(m ? MOOD_SCORE[m] : 0);
    }
    return out;
  }, [diaries]);

  const wordCloud = useMemo(() => {
    const counts = new Map<MoodKey, number>();
    diaries.forEach((d) => counts.set(d.mood, (counts.get(d.mood) ?? 0) + 1));
    return MOODS.map((m) => ({ ...m, count: counts.get(m.key) ?? 0 })).filter((x) => x.count > 0).sort((a, b) => b.count - a.count);
  }, [diaries]);

  const history = useMemo(
    () =>
      BADGES.filter((b) => badges[b.id]?.earnedAt)
        .map((b) => ({ ...b, at: badges[b.id].earnedAt as number }))
        .sort((a, b) => b.at - a.at),
    [badges],
  );

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <View style={styles.pad}>
        <PageHeader title="我的档案" onBack={() => router.back()} />
      </View>
      <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]}>
        <Card>
          <Text style={[ts.headline, { color: t.ink }]}>近 30 天心情曲线</Text>
          <Text style={[ts.caption, { color: t.inkSoft, marginTop: 2 }]}>连续陪伴 {streak.days} 天 · 共 {diaries.length} 篇日记</Text>
          <View style={{ marginTop: SPACING.md }}>
            {series.some((v) => v > 0) ? (
              <Sparkline values={series} color={t.accent} height={70} />
            ) : (
              <View style={[styles.blank, { borderColor: t.line }]}>
                <Text style={[ts.footnote, { color: t.inkSoft }]}>还没有记录，从写一篇日记开始吧 🌱</Text>
              </View>
            )}
          </View>
        </Card>

        <SectionTitle title="情绪词云" right={<Text style={[ts.caption, { color: t.inkTertiary }]}>字号 = 出现次数</Text>} />
        <Card style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-end', paddingVertical: SPACING.xl, gap: SPACING.sm }}>
          {wordCloud.length === 0 ? (
            <Text style={[ts.subheadline, { color: t.inkSoft }]}>暂无数据</Text>
          ) : (
            wordCloud.map((w) => {
              const max = wordCloud[0].count || 1;
              const size = 14 + Math.round((w.count / max) * 18);
              return (
                <View key={w.key} style={[styles.cloudChip, { borderColor: w.color }]}>
                  <Text style={{ fontSize: size, color: w.color, fontWeight: '800' }}>{w.emoji}</Text>
                  <Text style={{ fontSize: size * 0.55, color: t.ink, marginLeft: 4, fontWeight: '700' }}>
                    {w.label}×{w.count}
                  </Text>
                </View>
              );
            })
          )}
        </Card>

        <SectionTitle title="解锁历史" />
        {history.length === 0 ? (
          <Card>
            <Text style={[ts.subheadline, { color: t.inkSoft, textAlign: 'center', paddingVertical: SPACING.md }]}>
              还没有徽章。每一枚都对应一次小小的坚持 ✨
            </Text>
          </Card>
        ) : (
          <Card style={{ paddingVertical: SPACING.xs }}>
            {history.map((h, idx) => (
              <ListCell
                key={h.id}
                icon={<Text style={{ fontSize: 15 }}>{h.emoji}</Text>}
                iconColor={h.color + '33'}
                title={h.name}
                subtitle={h.desc}
                showSeparator={idx < history.length - 1}
                accessory={<Text style={[ts.caption, { color: t.inkTertiary }]}>{new Date(h.at).toLocaleDateString('zh-CN')}</Text>}
              />
            ))}
          </Card>
        )}

        <Text style={[ts.caption2, { color: t.inkTertiary, textAlign: 'center', marginTop: SPACING.xl, lineHeight: (ts.caption2.lineHeight ?? 14) + 5 }]}>
          档案仅展示你自己的数据，不与任何人比较{'\n'}（当前心情均值：{moodAvg(series)}）
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}

function moodAvg(series: number[]): string {
  const vals = series.filter((v) => v > 0);
  if (vals.length === 0) return '—';
  const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
  if (avg >= 4) return '偏明亮 ☀️';
  if (avg >= 2.5) return '平稳 🌿';
  return '需要多一点照顾 🌧️';
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  body: { padding: SPACING.lg, paddingTop: SPACING.xs },
  blank: { borderRadius: RADIUS.control, borderWidth: 1.5, borderStyle: 'dashed', paddingVertical: 22, alignItems: 'center' },
  cloudChip: { flexDirection: 'row', alignItems: 'center', borderWidth: 1.5, borderRadius: RADIUS.pill, paddingHorizontal: SPACING.md, paddingVertical: 6 },
});
