// 小棘设置页：性格四选 / 回复长度 / 长期记忆管理 / 清空对话
import React, { useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { Card, ListCell, PageHeader, PrimaryButton, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { PERSONALITIES, RADIUS, SPACING } from '@/theme';
import type { PersonalityKey } from '@/types';
import { clearServerHistory, getMemories, updateMemory, type MemoryRecord } from '@/services/companionApi';

const LEN_OPTIONS: { key: 'short' | 'mid' | 'long'; label: string; desc: string }[] = [
  { key: 'short', label: '简短', desc: '一两句话，点到为止' },
  { key: 'mid', label: '适中', desc: '有回应也有建议' },
  { key: 'long', label: '详细', desc: '像写小信一样认真回' },
];

export default function AgentSettings() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { personality, setPersonality, replyLen, setReplyLen, clearChats } = useAppState();
  const [confirmClear, setConfirmClear] = useState(false);
  const [memories, setMemories] = useState<MemoryRecord[]>([]);
  const [memoryError, setMemoryError] = useState('');
  const tabBarSpace = useTabBarSpace();

  React.useEffect(() => {
    let active = true;
    void getMemories().then((items) => { if (active) setMemories(items); })
      .catch((error: unknown) => { if (active) setMemoryError(error instanceof Error ? error.message : '无法读取小棘记忆'); });
    return () => { active = false; };
  }, []);

  const MEMORY_ICON: Record<string, string> = { profile: '🪪', preference: '💚', relationship: '🤝', goal: '🎯', correction: '✏️', event: '📅', emotion: '💭' };

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <View style={styles.pad}>
        <PageHeader title="小棘设置" onBack={() => router.back()} />
      </View>
      <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]}>
        <SectionTitle title="小棘的性格" right={<Text style={[ts.caption, { color: t.inkTertiary }]}>决定它怎么跟你说话</Text>} />
        <View style={styles.grid}>
          {PERSONALITIES.map((p) => {
            const active = personality === p.key;
            return (
              <Pressable
                key={p.key}
                onPress={() => setPersonality(p.key as PersonalityKey)}
                style={({ pressed }) => [
                  styles.perCard,
                  { backgroundColor: active ? t.accentDeep : t.surface, borderColor: active ? t.accentDeep : 'transparent' },
                  pressed && { transform: [{ scale: 0.97 }] },
                ]}
              >
                <Text style={styles.perEmoji}>{p.emoji}</Text>
                <Text style={[ts.subheadline, { color: active ? t.onAccent : t.ink, fontWeight: '600' }]}>{p.name}</Text>
                <Text style={[ts.caption, { color: active ? t.onAccent : t.inkSoft, marginTop: 2, lineHeight: (ts.caption.lineHeight ?? 16) + 2 }]}>{p.desc}</Text>
              </Pressable>
            );
          })}
        </View>

        <SectionTitle title="回复长度" />
        <Card style={{ paddingVertical: SPACING.xs }}>
          {LEN_OPTIONS.map((o, idx) => (
            <ListCell
              key={o.key}
              title={o.label}
              subtitle={o.desc}
              accessory="checkmark"
              selected={replyLen === o.key}
              showSeparator={idx < LEN_OPTIONS.length - 1}
              onPress={() => setReplyLen(o.key)}
            />
          ))}
        </Card>

        <SectionTitle title={`长期记忆 · ${memories.length} 条`} right={<Text style={[ts.caption, { color: t.inkTertiary }]}>小棘记住的事</Text>} />
        {!!memoryError && <Text style={[ts.footnote, { color: t.berry, marginBottom: SPACING.sm }]}>{memoryError}</Text>}
        {memories.length > 0 && (
          <Card style={{ paddingVertical: SPACING.xs }}>
            {memories.map((mo, idx) => (
              <ListCell
                key={mo.id}
                  icon={<Text style={{ fontSize: 15 }}>{MEMORY_ICON[mo.atoms?.[0]?.kind ?? ''] ?? '🧠'}</Text>}
                iconColor={t.gold + '33'}
                title={mo.atoms?.map((atom) => atom.evidence).join('；') || mo.content}
                subtitle={mo.content}
                showSeparator={idx < memories.length - 1}
                accessory={
                  <Pressable
                    hitSlop={10}
                    onPress={() =>
                      Alert.alert('忘掉这件事？', '小棘将不再记得这条内容。', [
                        { text: '再想想', style: 'cancel' },
                        { text: '忘掉', style: 'destructive', onPress: () => void updateMemory(mo.id, 'forget').then(() => setMemories((items) => items.filter((item) => item.id !== mo.id))).catch((error: unknown) => setMemoryError(error instanceof Error ? error.message : '记忆更新失败')) },
                      ])
                    }
                    style={styles.forgetBtn}
                  >
                    <Text style={[ts.footnote, { color: t.berry, fontWeight: '600' }]}>忘掉</Text>
                  </Pressable>
                }
              />
            ))}
          </Card>
        )}

        <SectionTitle title="对话数据" />
        <Card>
          <Text style={[ts.footnote, { color: t.inkSoft, lineHeight: (ts.footnote.lineHeight ?? 16) + 4, marginBottom: SPACING.md }]}>
            聊天记录保存在本机小棘服务中。清空后无法恢复。
          </Text>
          {confirmClear ? (
            <View style={{ flexDirection: 'row', gap: SPACING.sm }}>
              <PrimaryButton
                label="确认清空"
                color={t.berry}
                onPress={() => {
                  void clearServerHistory().then(() => {
                    clearChats();
                    setConfirmClear(false);
                    Alert.alert('已清空', '这段对话已从本机服务删除。');
                  }).catch((error: unknown) => Alert.alert('清空失败', error instanceof Error ? error.message : '请检查小棘服务连接'));
                }}
                style={{ flex: 1 }}
              />
              <PrimaryButton label="取消" variant="bordered" onPress={() => setConfirmClear(false)} style={{ flex: 1 }} />
            </View>
          ) : (
            <PrimaryButton label="清空全部对话" variant="bordered" onPress={() => setConfirmClear(true)} />
          )}
        </Card>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  body: { padding: SPACING.lg, paddingTop: SPACING.xs },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.sm },
  perCard: { width: '48.2%', borderRadius: RADIUS.card, borderWidth: 2, borderColor: 'transparent', padding: SPACING.md },
  perEmoji: { fontSize: 24, marginBottom: 4 },
  forgetBtn: { minWidth: 44, minHeight: 40, alignItems: 'center', justifyContent: 'center' },
});
