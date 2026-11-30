// 欢迎引导页：3 页横滑介绍
import React, { useRef, useState } from 'react';
import { FlatList, Pressable, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import type { ListRenderItemInfo } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAppState, useTheme } from '@/state/AppState';
import { RADIUS, SPACING } from '@/theme';
import { BreathingDot, PrimaryButton, useTextSet } from '@/components/ui';

interface Slide {
  emoji: string;
  title: string;
  body: string;
}

export default function Welcome() {
  const { width } = useWindowDimensions();
  const t = useTheme();
  const ts = useTextSet();
  const { completeOnboarding, appVersion } = useAppState();
  const [index, setIndex] = useState(0);
  const listRef = useRef<FlatList<Slide>>(null);

  const slides: Slide[] = [
    { emoji: '🏠', title: '陪伴乐园', body: '在小木屋里照顾你的虚拟小棘，换装、呼吸练习、发现自我小游戏，每天一点点。' },
    { emoji: '✍️', title: '记录与闯关', body: '写心情日记、说悄悄话；和好友组队闯过布兰博森林的章节，收集只属于你的成长徽章。' },
    { emoji: '🤖', title: 'Personal Agent 小棘', body: '情绪陪伴 + 办公生活助手：记待办、总结长文、陪你聊天。它记得你们之间的每一件事。' },
  ];

  const renderItem = ({ item }: ListRenderItemInfo<Slide>) => (
    <View style={[styles.slide, { width }]}>
      <View style={[styles.emojiWrap, { backgroundColor: t.surface }]}>
        <Text style={styles.emoji}>{item.emoji}</Text>
      </View>
      <Text style={[ts.title2, { color: t.ink, marginBottom: SPACING.sm }]}>{item.title}</Text>
      <Text style={[ts.body, { color: t.inkSoft, textAlign: 'center', lineHeight: (ts.body.lineHeight ?? 22) + 4 }]}>{item.body}</Text>
    </View>
  );

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top', 'bottom']}>
      <FlatList
        ref={listRef}
        data={slides}
        renderItem={renderItem}
        keyExtractor={(_, i) => `${i}`}
        horizontal
        pagingEnabled
        showsHorizontalScrollIndicator={false}
        onMomentumScrollEnd={(e) => setIndex(Math.round(e.nativeEvent.contentOffset.x / width))}
      />
      <View style={styles.dots}>
        {slides.map((_, i) => (
          <View key={i} style={[styles.dot, { backgroundColor: i === index ? t.accent : t.line }]} />
        ))}
      </View>
      <View style={styles.footer}>
        <PrimaryButton
          label={index === slides.length - 1 ? '开始陪伴之旅' : '下一页'}
          onPress={() => {
            if (index === slides.length - 1) {
              completeOnboarding(appVersion);
            } else {
              listRef.current?.scrollToOffset({ offset: (index + 1) * width, animated: true });
            }
          }}
        />
        <Pressable onPress={() => completeOnboarding(appVersion)} hitSlop={8} style={styles.skip}>
          <View style={styles.skipRow}>
            <BreathingDot size={8} color={t.inkTertiary} />
            <Text style={[ts.footnote, { color: t.inkTertiary }]}>跳过引导</Text>
          </View>
        </Pressable>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  slide: { alignItems: 'center', justifyContent: 'center', paddingHorizontal: 40, paddingBottom: 40 },
  emojiWrap: { width: 120, height: 120, borderRadius: 60, alignItems: 'center', justifyContent: 'center', marginBottom: SPACING.xxl },
  emoji: { fontSize: 56 },
  dots: { flexDirection: 'row', justifyContent: 'center', marginBottom: SPACING.lg },
  dot: { width: 8, height: 8, borderRadius: 4, marginHorizontal: 4 },
  footer: { paddingHorizontal: SPACING.xl, paddingBottom: SPACING.md },
  skip: { alignSelf: 'center', marginTop: SPACING.md },
  skipRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
});
