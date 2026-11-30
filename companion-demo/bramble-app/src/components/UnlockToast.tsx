// 解锁/徽章庆祝浮层：订阅全局 unlockQueue，自动轮播淡出（Skia 真折射液态玻璃）
import React, { useEffect, useRef, useState } from 'react';
import { Animated, StyleSheet, Text, View } from 'react-native';
import { useAppState } from '@/state/AppState';
import { LiquidGlass } from '@/components/LiquidGlass';
import { useTextSet, useThemeTokens } from '@/components/ui';
import { SPACING } from '@/theme';

export function UnlockToastHost() {
  const t = useThemeTokens();
  const ts = useTextSet();
  const { unlockQueue, dismissUnlock, motionOn } = useAppState();
  const current = unlockQueue[0];
  const opacity = useRef(new Animated.Value(0)).current;
  const translateY = useRef(new Animated.Value(-40)).current;
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (!current) {
      setVisible(false);
      return;
    }
    setVisible(true);
    if (motionOn) {
      translateY.setValue(-40);
      opacity.setValue(0);
      Animated.parallel([
        Animated.spring(translateY, { toValue: 0, useNativeDriver: true, friction: 7 }),
        Animated.timing(opacity, { toValue: 1, duration: 260, useNativeDriver: true }),
      ]).start();
    } else {
      translateY.setValue(0);
      opacity.setValue(1);
    }
    const timer = setTimeout(() => {
      if (motionOn) {
        Animated.parallel([
          Animated.timing(opacity, { toValue: 0, duration: 300, useNativeDriver: true }),
          Animated.timing(translateY, { toValue: -30, duration: 300, useNativeDriver: true }),
        ]).start(() => dismissUnlock(current.id));
      } else {
        dismissUnlock(current.id);
      }
    }, 3200);
    return () => clearTimeout(timer);
  }, [current, dismissUnlock, motionOn, opacity, translateY]);

  if (!visible || !current) return null;

  return (
    <View pointerEvents="box-none" style={styles.host}>
      <Animated.View style={{ opacity, transform: [{ translateY }], maxWidth: '92%' }}>
        <LiquidGlass
          preset="regular"
          radius={18}
          tint={t.gold}
          style={styles.toast}
        >
          <Text style={[styles.emoji, { marginRight: SPACING.md }]}>🎉</Text>
          <View style={{ flex: 1 }}>
            <Text style={[ts.subheadline, { color: t.ink, fontWeight: '600' }]}>{current.title}</Text>
            <Text style={[ts.caption, { color: t.inkSoft, marginTop: 2 }]} numberOfLines={2}>
              {current.desc}
            </Text>
          </View>
        </LiquidGlass>
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  host: { position: 'absolute', top: 60, left: 0, right: 0, alignItems: 'center', zIndex: 99 },
  toast: {
    flexDirection: 'row',
    alignItems: 'center',
    marginHorizontal: SPACING.xl,
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
  },
  emoji: { fontSize: 26 },
});
