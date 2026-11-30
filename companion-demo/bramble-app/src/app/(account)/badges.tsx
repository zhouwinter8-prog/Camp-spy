// 徽章墙：4 系列分组 + 已获得/剪影 + 详情浮层
import React, { useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { Card, PageHeader, useTextSet, useThemeTokens } from '@/components/ui';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { BADGES } from '@/data/static';
import { RADIUS, SPACING } from '@/theme';
import type { BadgeDef } from '@/types';

const SERIES: { key: BadgeDef['series']; name: string; emoji: string }[] = [
  { key: 'explore', name: '自我探索', emoji: '🧭' },
  { key: 'record', name: '自我记录', emoji: '📔' },
  { key: 'friend', name: '社交闯关', emoji: '🤝' },
  { key: 'life', name: '生活陪伴', emoji: '🏡' },
];

export default function BadgesPage() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { badges } = useAppState();
  const [detail, setDetail] = useState<BadgeDef | null>(null);
  const tabBarSpace = useTabBarSpace();

  const earnedCount = BADGES.filter((b) => badges[b.id]?.earnedAt).length;

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <View style={styles.pad}>
        <PageHeader title="徽章墙" onBack={() => router.back()} />
      </View>
      <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]}>
        <Card style={{ alignItems: 'center', paddingVertical: SPACING.xl }}>
          <Text style={{ fontSize: 30 }}>🏅</Text>
          <Text style={[ts.title3, { color: t.ink, marginTop: 6 }]}>已获得 {earnedCount} / {BADGES.length}</Text>
          <Text style={[ts.caption, { color: t.inkSoft, marginTop: 4 }]}>徽章只记录你的成长轨迹，不排名、不比较</Text>
        </Card>

        {SERIES.map((s) => {
          const list = BADGES.filter((b) => b.series === s.key);
          const got = list.filter((b) => badges[b.id]?.earnedAt).length;
          return (
            <View key={s.key} style={{ marginTop: SPACING.xxl }}>
              <View style={styles.seriesHead}>
                <Text style={[ts.headline, { color: t.ink }]}>{s.emoji} {s.name}</Text>
                <Text style={[ts.caption, { color: t.inkTertiary }]}>{got}/{list.length}</Text>
              </View>
              <View style={styles.grid}>
                {list.map((b) => {
                  const earnedAt = badges[b.id]?.earnedAt;
                  return (
                    <Pressable
                      key={b.id}
                      onPress={() => setDetail(b)}
                      style={({ pressed }) => [
                        styles.badgeCell,
                        { backgroundColor: t.surface, borderColor: earnedAt ? b.color : 'transparent', opacity: earnedAt ? 1 : 0.75 },
                        pressed && { transform: [{ scale: 0.96 }] },
                      ]}
                    >
                      <Text style={[styles.badgeEmoji, !earnedAt && { opacity: 0.25 }]}>{b.emoji}</Text>
                      <Text style={[ts.caption, { color: earnedAt ? t.ink : t.inkTertiary, fontWeight: '600', textAlign: 'center' }]} numberOfLines={1}>
                        {earnedAt ? b.name : '？？？'}
                      </Text>
                      {!!earnedAt && <Text style={[ts.caption2, { color: t.inkTertiary, marginTop: 2 }]}>{new Date(earnedAt).toLocaleDateString('zh-CN')}</Text>}
                    </Pressable>
                  );
                })}
              </View>
            </View>
          );
        })}
      </ScrollView>

      <Modal visible={!!detail} transparent animationType="fade" onRequestClose={() => setDetail(null)}>
        <Pressable style={styles.mask} onPress={() => setDetail(null)}>
          {detail && (
            <Pressable style={[styles.detailCard, { backgroundColor: t.surface }]} onPress={() => {}}>
              <View style={[styles.detailIcon, { backgroundColor: detail.color + '22', borderColor: detail.color }]}>
                <Text style={{ fontSize: 40 }}>{badges[detail.id]?.earnedAt ? detail.emoji : '🔒'}</Text>
              </View>
              <Text style={[ts.title3, { color: t.ink, marginTop: SPACING.md, textAlign: 'center' }]}>
                {badges[detail.id]?.earnedAt ? detail.name : `${detail.name}（未获得）`}
              </Text>
              <Text style={[ts.footnote, { color: t.inkSoft, marginTop: 6, textAlign: 'center' }]}>达成条件：{detail.desc}</Text>
              <View style={[styles.storyBox, { backgroundColor: t.surfaceAlt }]}>
                <Text style={[ts.subheadline, { color: t.ink, textAlign: 'center', lineHeight: (ts.subheadline.lineHeight ?? 20) + 4 }]}>“{detail.story}”</Text>
              </View>
              <Pressable style={[styles.closeBtn, { backgroundColor: t.accentDeep }]} onPress={() => setDetail(null)}>
                <Text style={[ts.callout, { color: t.onAccent, fontWeight: '600' }]}>知道啦</Text>
              </Pressable>
            </Pressable>
          )}
        </Pressable>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  body: { padding: SPACING.lg, paddingTop: SPACING.xs },
  seriesHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: SPACING.sm },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.sm },
  badgeCell: { width: '31.2%', borderRadius: RADIUS.control, borderWidth: 1.5, paddingVertical: 14, alignItems: 'center', minHeight: 92, gap: 2 },
  badgeEmoji: { fontSize: 26 },
  mask: { flex: 1, backgroundColor: 'rgba(20,22,15,0.55)', alignItems: 'center', justifyContent: 'center', padding: 30 },
  detailCard: { width: '100%', borderRadius: RADIUS.sheet, padding: SPACING.xxl, alignItems: 'center' },
  detailIcon: { width: 84, height: 84, borderRadius: 42, borderWidth: 2, alignItems: 'center', justifyContent: 'center' },
  storyBox: { borderRadius: RADIUS.control, padding: SPACING.md, marginTop: SPACING.md, alignSelf: 'stretch' },
  closeBtn: { borderRadius: RADIUS.control, paddingHorizontal: 34, minHeight: 48, alignItems: 'center', justifyContent: 'center', marginTop: SPACING.lg },
});
