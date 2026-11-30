// 闯关主页：章节地图 + 关卡节点
import React, { useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { GlowBackdrop, useTextSet, useThemeTokens } from '@/components/ui';
import { useLayoutMetrics } from '@/hooks/useLayoutMetrics';
import { CHAPTERS, LEVELS } from '@/data/static';
import { RADIUS, SPACING } from '@/theme';
import { storage } from '@/utils/storage';
import type { LevelProgress } from '@/types';

const K_LEVELS = 'bb_level_progress_v1';

export function loadLevelProgress(): Record<string, LevelProgress> {
  const raw = storage.get<Record<string, Partial<LevelProgress>>>(K_LEVELS, {});
  const out: Record<string, LevelProgress> = {};
  Object.entries(raw ?? {}).forEach(([k, v]) => {
    out[k] = { stars: typeof v?.stars === 'number' ? Math.max(0, Math.min(3, v.stars)) : 0 };
  });
  return out;
}

export function saveLevelProgress(p: Record<string, LevelProgress>) {
  storage.set(K_LEVELS, p);
}

export default function QuestIndex() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const m = useLayoutMetrics();
  const [progress, setProgress] = useState<Record<string, LevelProgress>>(() => loadLevelProgress());

  const totalStars = useMemo(() => Object.values(progress).reduce((a, b) => a + b.stars, 0), [progress]);

  const chapterUnlocked = (idx: number): boolean => {
    // 全章节开放：体验版不做星级门槛，所有功能直接可玩
    void idx;
    return true;
  };

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <GlowBackdrop />
      <ScrollView
        contentContainerStyle={[styles.body, { paddingBottom: SPACING.xl }, m.isWide && styles.wideBody]}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.headRow}>
          <Text style={[ts.largeTitle, { color: t.ink }]}>闯关</Text>
        </View>

        {/* 章节与节点 */}
        {CHAPTERS.map((ch, ci) => {
          const unlocked = chapterUnlocked(ci);
          const levels = LEVELS.filter((l) => l.chapterId === ch.id);
          return (
            <View key={ch.id} style={{ marginTop: SPACING.xxl }}>
              <View style={[styles.chapterHead, { backgroundColor: unlocked ? ch.color : t.line }]}>
                <Text style={[ts.headline, { color: '#FFFDF6' }]}>{unlocked ? '🗺️' : '🔒'} {ch.name}</Text>
                <Text style={[ts.footnote, { color: 'rgba(255,253,246,0.85)', marginTop: 2 }]}>{unlocked ? ch.theme : `累计 ${ch.needStars} ⭐ 解锁本章（当前 ${totalStars}）`}</Text>
              </View>
              <View style={styles.nodeRow}>
                {levels.map((lv) => {
                  const stars = progress[lv.id]?.stars ?? 0;
                  const clickable = unlocked;
                  return (
                    <Pressable
                      key={lv.id}
                      disabled={!clickable}
                      onPress={() => router.push({ pathname: '/(tabs)/(quest)/level/[id]', params: { id: lv.id } })}
                      style={({ pressed }) => [
                        styles.node,
                        { backgroundColor: t.surface, borderColor: clickable ? ch.color : t.line, opacity: clickable ? 1 : 0.55 },
                        pressed && clickable && { transform: [{ scale: 0.96 }] },
                      ]}
                    >
                      <Text style={styles.nodeEmoji}>{lv.type === 'coop' ? '👥' : stars > 0 ? '⭐' : '🌲'}</Text>
                      <Text style={[ts.caption, { color: t.ink, fontWeight: '600', textAlign: 'center' }]} numberOfLines={2}>{lv.title}</Text>
                      <View style={styles.starRow}>
                        {[1, 2, 3].map((s) => (
                          <Text key={s} style={{ fontSize: 10, color: s <= stars ? '#E3A93C' : t.line }}>●</Text>
                        ))}
                      </View>
                    </Pressable>
                  );
                })}
              </View>
            </View>
          );
        })}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  body: { padding: SPACING.lg },
  wideBody: { maxWidth: 640, width: '100%', alignSelf: 'center' },
  headRow: { paddingTop: SPACING.sm },
  chapterHead: { borderRadius: RADIUS.control, padding: SPACING.md },
  nodeRow: { flexDirection: 'row', flexWrap: 'wrap', marginTop: SPACING.sm, gap: SPACING.sm },
  node: { width: '31.2%', borderRadius: RADIUS.control, borderWidth: 1.5, paddingVertical: 12, alignItems: 'center', minHeight: 96, gap: 3 },
  nodeEmoji: { fontSize: 20 },
  starRow: { flexDirection: 'row', gap: 2 },
});
