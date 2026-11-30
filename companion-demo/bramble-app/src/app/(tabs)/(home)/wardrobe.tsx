// 换装间：配饰陈列 / 试戴，全部服饰开放使用
import React from 'react';
import { Image, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { BreathingDot, Card, PageHeader, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { IMAGES, RADIUS, SPACING } from '@/theme';
import { OUTFITS } from '@/data/static';
import type { OutfitSlot } from '@/types';

const SLOTS: { key: OutfitSlot; name: string }[] = [
  { key: 'coat', name: '外套' },
  { key: 'hat', name: '帽子' },
  { key: 'scarf', name: '围巾' },
  { key: 'glasses', name: '眼镜' },
  { key: 'bag', name: '小包' },
];

export default function Wardrobe() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { worn, wearOutfit } = useAppState();
  const tabBarSpace = useTabBarSpace();

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <View style={styles.pad}>
        <PageHeader title="小棘换装间" onBack={() => router.back()} />
      </View>
      <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]} showsVerticalScrollIndicator={false}>
        {/* 试戴预览：图在上、佩戴信息在下 */}
        <Card style={{ padding: 0, overflow: 'hidden' }}>
          <Image source={{ uri: IMAGES.wardrobe }} style={styles.previewImg} resizeMode="cover" />
          <View style={styles.previewFooter}>
            <View style={styles.hogWrap}>
              <BreathingDot size={56} color={worn.coat ? (OUTFITS.find((o) => o.id === worn.coat)?.color ?? t.accent) : t.accent} />
              <Text style={styles.hogEmoji}>🦔</Text>
            </View>
            <View style={[styles.wearRow, { flex: 1 }]}>
              {SLOTS.map((s) => {
                const item = OUTFITS.find((o) => o.id === worn[s.key]);
                return (
                  <View key={s.key} style={[styles.wearChip, { backgroundColor: t.surfaceAlt }]}>
                    <Text style={[ts.caption2, { color: item ? t.ink : t.inkTertiary, fontWeight: item ? '600' : '400' }]}>
                      {item ? `${item.emoji}${item.name}` : `${s.name}·无`}
                    </Text>
                  </View>
                );
              })}
            </View>
          </View>
        </Card>

        {SLOTS.map((slot) => (
          <View key={slot.key}>
            <SectionTitle title={slot.name} />
            <View style={styles.grid}>
              {OUTFITS.filter((o) => o.slot === slot.key).map((o) => {
                const wearing = worn[slot.key] === o.id;
                return (
                  <Pressable
                    key={o.id}
                    onPress={() => wearOutfit(slot.key, o.id)}
                    style={({ pressed }) => [
                      styles.item,
                      { backgroundColor: t.surface, borderColor: wearing ? t.accent : 'transparent' },
                      pressed && { transform: [{ scale: 0.97 }] },
                    ]}
                  >
                    <View style={[styles.itemSwatch, { backgroundColor: o.color }]}>
                      <Text style={styles.itemEmoji}>{o.emoji}</Text>
                    </View>
                    <Text style={[ts.subheadline, { color: t.ink, fontWeight: '600' }]} numberOfLines={1}>
                      {o.name}
                    </Text>
                    <Text style={[ts.caption, { color: t.accentDeep, marginTop: 2 }]} numberOfLines={2}>
                      {wearing ? '佩戴中 ✓' : '点击佩戴'}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
          </View>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  body: { padding: SPACING.lg, paddingTop: SPACING.xs },
  previewImg: { width: '100%', height: 170 },
  previewFooter: { padding: SPACING.md, flexDirection: 'row', alignItems: 'center', gap: SPACING.md },
  hogWrap: { width: 64, height: 64, alignItems: 'center', justifyContent: 'center' },
  hogEmoji: { position: 'absolute', fontSize: 34 },
  wearRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 5 },
  wearChip: { borderRadius: RADIUS.pill, paddingHorizontal: 9, paddingVertical: 4 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.sm },
  item: { width: '48.2%', borderRadius: RADIUS.card, borderWidth: 2, borderColor: 'transparent', padding: SPACING.md },
  itemSwatch: { width: 42, height: 42, borderRadius: 21, alignItems: 'center', justifyContent: 'center', marginBottom: SPACING.sm },
  itemEmoji: { fontSize: 20 },
});
