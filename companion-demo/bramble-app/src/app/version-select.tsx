// 版本选择页：青少年版 / 成人版双卡片
import React, { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAppState, useTheme } from '@/state/AppState';
import { getTheme, RADIUS, SPACING } from '@/theme';
import type { AppVersion } from '@/types';
import { BreathingDot, PrimaryButton, useTextSet } from '@/components/ui';

const OPTIONS: { key: AppVersion; emoji: string; title: string; sub: string; points: string[] }[] = [
  {
    key: 'teen',
    emoji: '🌱',
    title: '青少年版',
    sub: '晨光森林 · 安全纯净',
    points: ['内容严格筛选，故事百科好习惯', '小棘走安全陪伴模式', '家校合作与家长关怀入口'],
  },
  {
    key: 'adult',
    emoji: '🌙',
    title: '成人版',
    sub: '暮林电台 · 私密倾听',
    points: ['耳机悄悄话，成熟话题开放聊', '长期记忆，记住你的偏好与经历', '办公生活 Personal Agent 全能力'],
  },
];

export default function VersionSelect() {
  const router = useRouter();
  const { completeOnboarding, colorScheme } = useAppState();
  const t = useTheme();
  const ts = useTextSet();
  const [picked, setPicked] = useState<AppVersion | null>(null);

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top', 'bottom']}>
      <ScrollView contentContainerStyle={styles.body}>
        <View style={styles.titleRow}>
          <BreathingDot size={12} />
          <Text style={[ts.caption, { marginLeft: 8, color: t.inkTertiary, fontWeight: '600', letterSpacing: 1 }]}>
            欢迎来到布兰博森林
          </Text>
        </View>
        <Text style={[ts.title1, { color: t.ink, marginBottom: 6 }]}>{'你想以哪种方式\n被陪伴？'}</Text>
        <Text style={[ts.subheadline, { color: t.inkSoft, marginBottom: SPACING.xl, lineHeight: ts.subheadline.lineHeight }]}>
          版本决定界面氛围与安全策略，之后可在「设置」中切换。
        </Text>

        {OPTIONS.map((o) => {
          const theme = getTheme(o.key, colorScheme);
          const active = picked === o.key;
          return (
            <Pressable
              key={o.key}
              onPress={() => setPicked(o.key)}
              style={({ pressed }) => [
                styles.card,
                { backgroundColor: theme.surface, borderColor: active ? theme.accent : 'transparent' },
                pressed && { opacity: 0.9 },
                active && { borderWidth: 2 },
              ]}
            >
              <View style={styles.cardHead}>
                <View style={[styles.emojiWrap, { backgroundColor: theme.surfaceAlt }]}>
                  <Text style={styles.emoji}>{o.emoji}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={[ts.headline, { color: theme.ink }]}>{o.title}</Text>
                  <Text style={[ts.footnote, { color: theme.inkSoft, marginTop: 2 }]}>{o.sub}</Text>
                </View>
                <View style={[styles.radio, { borderColor: active ? theme.accent : theme.line }]}>
                  {active && <View style={[styles.radioDot, { backgroundColor: theme.accent }]} />}
                </View>
              </View>
              {o.points.map((p) => (
                <Text key={p} style={[ts.footnote, { color: theme.inkSoft, lineHeight: (ts.footnote.lineHeight ?? 16) + 4 }]}>
                  · {p}
                </Text>
              ))}
            </Pressable>
          );
        })}

        <PrimaryButton
          label={picked === 'teen' ? '进入青少年版' : picked === 'adult' ? '进入成人版' : '请先选择一个版本'}
          disabled={!picked}
          onPress={() => {
            if (picked) {
              completeOnboarding(picked);
              // 直接进入对应模式的主界面，不要停在版本选择页
              router.replace('/(tabs)');
            }
          }}
          style={{ marginTop: SPACING.lg }}
        />
        <Pressable onPress={() => router.replace('/')} hitSlop={8} style={styles.back}>
          <Text style={[ts.footnote, { color: t.inkTertiary }]}>返回启动页</Text>
        </Pressable>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  body: { padding: SPACING.xl, paddingBottom: 48 },
  titleRow: { flexDirection: 'row', alignItems: 'center', marginBottom: SPACING.sm },
  card: { borderRadius: RADIUS.card, borderWidth: 2, borderColor: 'transparent', padding: SPACING.lg, marginBottom: SPACING.md },
  cardHead: { flexDirection: 'row', alignItems: 'center', marginBottom: SPACING.sm },
  emojiWrap: { width: 48, height: 48, borderRadius: 24, alignItems: 'center', justifyContent: 'center', marginRight: SPACING.md },
  emoji: { fontSize: 24 },
  radio: { width: 22, height: 22, borderRadius: 11, borderWidth: 2, alignItems: 'center', justifyContent: 'center' },
  radioDot: { width: 10, height: 10, borderRadius: 5 },
  back: { alignSelf: 'center', marginTop: SPACING.md },
});
