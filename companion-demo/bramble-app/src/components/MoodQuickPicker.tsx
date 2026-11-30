// 心情快选浮层：Skia 真折射玻璃 sheet
import React from 'react';
import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import type { MoodKey } from '@/types';
import { MOODS, RADIUS, SPACING } from '@/theme';
import { useTextSet, useThemeTokens } from '@/components/ui';
import { LiquidGlass } from '@/components/LiquidGlass';

export function MoodQuickPicker({
  visible,
  onClose,
  onPick,
}: {
  visible: boolean;
  onClose: () => void;
  onPick: (mood: MoodKey) => void;
}) {
  const t = useThemeTokens();
  const ts = useTextSet();
  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <Pressable style={styles.mask} onPress={onClose}>
        <Pressable
          style={[styles.sheet, { backgroundColor: t.surface }]}
          onPress={(e) => e.stopPropagation()}
        >
          {/* 顶部把手区：clear 档玻璃横条（浮层控件用更通透材质） */}
          <LiquidGlass preset="clear" radius={RADIUS.pill} tint={t.accent} style={styles.handleBar}>
            <Text style={[ts.title3, { color: t.ink, textAlign: 'center' }]}>此刻的你，像哪种天气？</Text>
          </LiquidGlass>
          <View style={styles.grid}>
            {MOODS.map((m) => (
              <Pressable
                key={m.key}
                onPress={() => onPick(m.key)}
                style={({ pressed }) => [
                  styles.cell,
                  { backgroundColor: t.surfaceAlt, borderColor: pressed ? m.color : 'transparent' },
                ]}
              >
                <Text style={styles.emoji}>{m.emoji}</Text>
                <Text style={[ts.caption, { color: t.ink, fontWeight: '600' }]}>{m.label}</Text>
              </Pressable>
            ))}
          </View>
          <Pressable onPress={onClose} hitSlop={10} style={styles.cancel}>
            <Text style={[ts.footnote, { color: t.inkSoft }]}>先不记了</Text>
          </Pressable>
        </Pressable>
      </Pressable>
    </Modal>
  );
}

const styles = StyleSheet.create({
  mask: { flex: 1, backgroundColor: 'rgba(20,22,15,0.55)', justifyContent: 'flex-end' },
  sheet: { borderTopLeftRadius: RADIUS.sheet, borderTopRightRadius: RADIUS.sheet, padding: SPACING.xxl, paddingBottom: 34 },
  handleBar: { minHeight: 52, alignItems: 'center', justifyContent: 'center', paddingHorizontal: SPACING.lg, marginBottom: SPACING.lg },
  grid: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: SPACING.sm },
  cell: { width: '30%', borderRadius: RADIUS.control, borderWidth: 2, paddingVertical: 14, alignItems: 'center', gap: 6 },
  emoji: { fontSize: 28 },
  cancel: { alignSelf: 'center', marginTop: SPACING.lg, minWidth: 44, minHeight: 44, alignItems: 'center', justifyContent: 'center' },
});
