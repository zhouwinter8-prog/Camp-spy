// 写日记页：新建 / 编辑（带 id 参数）
import React, { useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useAppState, todayStr } from '@/state/AppState';
import { Card, PageHeader, PrimaryButton, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { DIARY_STICKERS, MOODS, RADIUS, SPACING, moodOf } from '@/theme';
import type { MoodKey } from '@/types';

export default function WriteDiary() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const params = useLocalSearchParams<{ id?: string }>();
  const { diaries, addDiary, updateDiary } = useAppState();
  const tabBarSpace = useTabBarSpace();

  const editing = params.id ? diaries.find((d) => d.id === params.id) : undefined;
  const [content, setContent] = useState(editing?.content ?? '');
  const [mood, setMood] = useState<MoodKey>(editing?.mood ?? 'calm');
  const [sticker, setSticker] = useState<number | undefined>(editing?.imageIndex);
  const [shake, setShake] = useState(false);

  const save = () => {
    if (!content.trim()) {
      setShake(true);
      setTimeout(() => setShake(false), 500);
      return;
    }
    if (editing) {
      updateDiary(editing.id, { content: content.trim(), mood, imageIndex: sticker });
    } else {
      addDiary({ date: todayStr(), mood, content: content.trim(), imageIndex: sticker });
    }
    router.back();
  };

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
        <View style={styles.pad}>
          <PageHeader
            title={editing ? '编辑日记' : '写日记'}
            onBack={() => router.back()}
            right={<Pressable onPress={save} hitSlop={8} style={styles.headerBtn}><Text style={[ts.headline, { color: t.accentDeep }]}>{'保存'}</Text></Pressable>}
          />
        </View>
        <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]} keyboardShouldPersistTaps="handled">
          <SectionTitle title="此刻的心情" />
          <View style={styles.moodRow}>
            {MOODS.map((mo) => (
              <Pressable
                key={mo.key}
                onPress={() => setMood(mo.key)}
                style={({ pressed }) => [
                  styles.moodCell,
                  { backgroundColor: mood === mo.key ? mo.color + '33' : t.surface, borderColor: mood === mo.key ? mo.color : 'transparent' },
                  pressed && { transform: [{ scale: 0.94 }] },
                ]}
              >
                <Text style={styles.moodEmoji}>{mo.emoji}</Text>
                <Text style={[ts.caption, { color: t.ink, fontWeight: '600' }]}>{mo.label}</Text>
              </Pressable>
            ))}
          </View>

          <SectionTitle title="今天想记下什么？" />
          <TextInput
            value={content}
            onChangeText={setContent}
            multiline
            placeholder="哪怕一个词也可以…"
            placeholderTextColor={t.inkTertiary}
            style={[
              styles.input,
              ts.body,
              { backgroundColor: t.surface, color: t.ink },
              shake && { borderColor: t.berry },
            ]}
          />
          {shake && <Text style={[ts.caption, { color: t.berry, marginTop: 6 }]}>哪怕一个词也可以 ✍️</Text>}

          <SectionTitle title="贴一张小贴纸（可选）" />
          <Card>
            <View style={styles.stickerRow}>
              {DIARY_STICKERS.map((s, i) => (
                <Pressable
                  key={s}
                  onPress={() => setSticker(sticker === i ? undefined : i)}
                  style={[styles.stickerCell, { backgroundColor: sticker === i ? t.surfaceAlt : 'transparent', borderColor: sticker === i ? t.accent : 'transparent' }]}
                >
                  <Text style={styles.stickerEmoji}>{s}</Text>
                </Pressable>
              ))}
            </View>
            <Text style={[ts.caption2, { color: t.inkTertiary, marginTop: SPACING.sm, lineHeight: (ts.caption2.lineHeight ?? 14) + 4 }]}>本期使用应用内贴纸，真实图片上传将在接入云端后开放。</Text>
          </Card>

          <PrimaryButton label={editing ? '更新这篇日记' : `保存 · ${todayStr()} · ${moodOf(mood).label}`} onPress={save} style={{ marginTop: SPACING.xl }} />
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  body: { padding: SPACING.lg, paddingTop: 0 },
  headerBtn: { minWidth: 44, minHeight: 44, alignItems: 'center', justifyContent: 'center' },
  moodRow: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.sm },
  moodCell: { width: '31.2%', borderRadius: RADIUS.control, borderWidth: 1.5, paddingVertical: 10, alignItems: 'center', gap: 2 },
  moodEmoji: { fontSize: 24 },
  input: { minHeight: 150, borderRadius: RADIUS.card, borderWidth: 1.5, borderColor: 'transparent', padding: SPACING.md, textAlignVertical: 'top' },
  stickerRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  stickerCell: { width: 46, height: 46, borderRadius: RADIUS.control, borderWidth: 1.5, alignItems: 'center', justifyContent: 'center' },
  stickerEmoji: { fontSize: 22 },
});
