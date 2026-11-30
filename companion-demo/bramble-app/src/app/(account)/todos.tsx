// 待办清单：小棘生成的待办 + 手动添加 / 勾选 / 删除
import React, { useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { Card, Chip, EmptyState, FilterRow, PageHeader, PrimaryButton, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { RADIUS, SPACING } from '@/theme';

export default function TodosPage() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { todos, addTodo, toggleTodo, removeTodo } = useAppState();
  const [title, setTitle] = useState('');
  const [filter, setFilter] = useState<'all' | 'open' | 'done'>('all');
  const tabBarSpace = useTabBarSpace();

  const shown = todos.filter((x) => (filter === 'all' ? true : filter === 'open' ? !x.done : x.done));
  const openCount = todos.filter((x) => !x.done).length;

  const submit = () => {
    const v = title.trim();
    if (!v) {
      Alert.alert('写点什么吧', '先输入待办内容再添加。');
      return;
    }
    addTodo({ title: v });
    setTitle('');
  };

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <View style={styles.pad}>
        <PageHeader title="待办清单" onBack={() => router.back()} />
      </View>
      <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]} keyboardShouldPersistTaps="handled">
        <Card style={{ padding: SPACING.sm }}>
          <View style={styles.addRow}>
            <TextInput
              value={title}
              onChangeText={setTitle}
              placeholder="想做什么？说给小棘也行～"
              placeholderTextColor={t.inkTertiary}
              maxLength={60}
              onSubmitEditing={submit}
              returnKeyType="done"
              style={[styles.input, ts.body, { backgroundColor: t.surfaceAlt, color: t.ink, flex: 1 }]}
            />
            <PrimaryButton label="添加" onPress={submit} />
          </View>
        </Card>

        <SectionTitle title={`共 ${todos.length} 件 · 未完成 ${openCount}`} />
        <FilterRow>
          {(['all', 'open', 'done'] as const).map((f) => (
            <Chip key={f} label={f === 'all' ? '全部' : f === 'open' ? '未完成' : '已完成'} selected={filter === f} onPress={() => setFilter(f)} />
          ))}
        </FilterRow>

        {shown.length === 0 ? (
          <EmptyState emoji="🍃" text={filter === 'done' ? '这里空空如也。完成一件待办，就会出现在这里。' : '这里空空如也。对小棘说「明天三点提醒我交周报」，待办卡片会自动飞进来。'} />
        ) : (
          <Card style={{ paddingVertical: SPACING.xs, marginTop: SPACING.md }}>
            {shown.map((todo, idx) => (
              <View key={todo.id}>
                <View style={styles.row}>
                  <Pressable hitSlop={10} onPress={() => toggleTodo(todo.id)} style={({ pressed }) => [styles.check, { borderColor: t.accent }, todo.done && { backgroundColor: t.accent }, pressed && { transform: [{ scale: 0.9 }] }]}>
                    {todo.done && <Text style={{ color: t.onAccent, fontSize: 12, fontWeight: '800' }}>✓</Text>}
                  </Pressable>
                  <View style={{ flex: 1 }}>
                    <Text style={[ts.body, { color: todo.done ? t.inkTertiary : t.ink, textDecorationLine: todo.done ? 'line-through' : 'none' }]}>{todo.title}</Text>
                    {!!todo.timeText && <Text style={[ts.caption, { color: t.berry, marginTop: 2 }]}>⏰ {todo.timeText}</Text>}
                  </View>
                  <Pressable hitSlop={10} onPress={() => Alert.alert('删除这条待办？', todo.title, [{ text: '取消', style: 'cancel' }, { text: '删除', style: 'destructive', onPress: () => removeTodo(todo.id) }])} style={styles.delBtn}>
                    <Text style={{ color: t.inkTertiary, fontSize: 15 }}>✕</Text>
                  </Pressable>
                </View>
                {idx < shown.length - 1 && <View style={[styles.sep, { backgroundColor: t.line, marginLeft: SPACING.lg + 24 + SPACING.md }]} />}
              </View>
            ))}
          </Card>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  body: { padding: SPACING.lg, paddingTop: SPACING.xs },
  addRow: { flexDirection: 'row', alignItems: 'center', gap: SPACING.sm },
  input: { borderRadius: RADIUS.control, paddingHorizontal: SPACING.md, minHeight: 48 },
  row: { flexDirection: 'row', alignItems: 'center', minHeight: 58, paddingVertical: 10, gap: SPACING.md },
  check: { width: 24, height: 24, borderRadius: 8, borderWidth: 2, alignItems: 'center', justifyContent: 'center' },
  delBtn: { width: 32, height: 32, borderRadius: 16, alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(128,128,128,0.15)' },
  sep: { height: StyleSheet.hairlineWidth },
});
