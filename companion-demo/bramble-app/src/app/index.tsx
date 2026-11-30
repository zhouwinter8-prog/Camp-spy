import React, { useEffect, useRef, useState } from 'react';
import { Animated, ImageBackground, Pressable, StyleSheet, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAppState, useTheme } from '@/state/AppState';
import { useTextSet } from '@/components/ui';

const SPLASH = require('../../assets/splash.png');

function SplashGate() {
  const router = useRouter();
  const { ready, onboarded } = useAppState();
  const t = useTheme();
  const ts = useTextSet();
  const opacity = useRef(new Animated.Value(1)).current;
  const [showSkip, setShowSkip] = useState(false);

  useEffect(() => {
    const t1 = setTimeout(() => setShowSkip(true), 900);
    return () => clearTimeout(t1);
  }, []);

  useEffect(() => {
    if (!ready) return;
    const timer = setTimeout(() => {
      Animated.timing(opacity, { toValue: 0, duration: 350, useNativeDriver: false }).start(() => {
        console.info('[SplashGate] 启动分流完成，onboarded=', onboarded);
        if (onboarded) router.replace('/(tabs)');
        else router.replace('/version-select');
      });
    }, 1400);
    return () => clearTimeout(timer);
  }, [ready, onboarded, opacity, router]);

  const go = () => {
    if (!ready) return;
    if (onboarded) router.replace('/(tabs)');
    else router.replace('/version-select');
  };

  return (
    <View style={[styles.root, { backgroundColor: t.bg }]}>
      <Animated.View style={[StyleSheet.absoluteFill as object, { opacity }]}>
        <ImageBackground source={SPLASH} style={styles.img} resizeMode="cover" />
      </Animated.View>
      <View pointerEvents="box-none" style={styles.bottomWrap}>
        <Text style={[ts.title2, { fontWeight: '800', color: t.ink, letterSpacing: 2 }]}>BRAMBLE · 小棘</Text>
        <Text style={[ts.subheadline, { marginTop: 8, color: t.inkSoft }]}>布兰博森林，接住你的每一种心情</Text>
        {showSkip && (
          <Pressable onPress={go} style={styles.skip} hitSlop={10}>
            <Text style={[ts.callout, { color: t.accentDeep, fontWeight: '600' }]}>轻触进入 →</Text>
          </Pressable>
        )}
      </View>
    </View>
  );
}

export default function Index() {
  const t = useTheme();
  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bg }]} edges={['top', 'bottom']}>
      <SplashGate />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  root: { flex: 1 },
  img: { position: 'absolute', left: 0, right: 0, top: 0, bottom: 0, width: '100%', height: '100%' },
  bottomWrap: { position: 'absolute', left: 0, right: 0, bottom: 60, alignItems: 'center' },
  skip: { marginTop: 26, paddingHorizontal: 18, paddingVertical: 10, borderRadius: 999, backgroundColor: 'rgba(255,253,246,0.85)' },
});
