// 非 iOS 平台降级：进入账户页，原生 SwiftUI 菜单由 AccountMenu.ios.tsx 提供
import React from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { GlassPressable } from '@/components/LiquidGlass';
import { useAppState } from '@/state/AppState';
import { useThemeTokens } from '@/components/ui';

export default function AccountMenu() {
  const router = useRouter();
  const t = useThemeTokens();
  const { profile } = useAppState();

  return (
    <GlassPressable onPress={() => router.push('/(account)')} preset="clear" radius={22} tint={t.accent} hitSlop={6} style={styles.avatar}>
      <View style={[styles.avatarInner, { backgroundColor: t.surface }]}>
        {profile.avatarUri ? (
          <Image source={{ uri: profile.avatarUri }} style={styles.avatarImage} resizeMode="cover" />
        ) : (
          <Text style={styles.avatarEmoji}>{profile.avatarEmoji}</Text>
        )}
      </View>
    </GlassPressable>
  );
}

const styles = StyleSheet.create({
  avatar: { width: 48, height: 48 },
  avatarInner: { width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center' },
  avatarEmoji: { fontSize: 22 },
  avatarImage: { width: 44, height: 44, borderRadius: 22 },
});
