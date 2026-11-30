// 教师端 · 班级聚合看板（演示码 TEACHER）：发布打卡任务 + 班级情绪天气
import React, { useMemo, useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { Card, MiniBars, PageHeader, PrimaryButton, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { SEED_TASKS } from '@/data/static';
import { RADIUS, SPACING } from '@/theme';
import type { ClassCheckinTask } from '@/types';

const K_TASKS = 'bb_class_tasks_v1';
import { storage } from '@/utils/storage';

export default function TeacherPage() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { diaries } = useAppState();
  const tabBarSpace = useTabBarSpace();

  const [code, setCode] = useState('');
  const [authed, setAuthed] = useState(false);
  const [tasks, setTasks] = useState<ClassCheckinTask[]>(() => {
    const raw = storage.get<unknown[]>(K_TASKS, []);
    return Array.isArray(raw) && raw.length > 0 ? (raw as ClassCheckinTask[]) : SEED_TASKS;
  });
  const [newTitle, setNewTitle] = useState('');
  const [newDate, setNewDate] = useState('');

  // 班级聚合情绪天气：以本机记录为样本，模拟 42 人班级的分布
  const classMood = useMemo(() => {
    const map: Record<string, number> = {};
    diaries.forEach((d) => (map[d.mood] = (map[d.mood] ?? 0) + 1));
    const base = [
      { label: '开心', value: 12 + (map.happy ?? 0) },
      { label: '平静', value: 14 + (map.calm ?? 0) },
      { label: '好奇', value: 6 + (map.curious ?? 0) },
      { label: '疲惫', value: 5 + (map.tired ?? 0) },
      { label: '低落', value: 3 + (map.sad ?? 0) },
      { label: '烦躁', value: 2 + (map.angry ?? 0) },
    ];
    return base;
  }, [diaries]);

  const total = classMood.reduce((a, b) => a + b.value, 0);
  const sunny = classMood[0].value + classMood[1].value + classMood[2].value;
  const needCare = classMood[3].value + classMood[4].value + classMood[5].value;

  const publish = () => {
    const title = newTitle.trim();
    if (!title) {
      Alert.alert('任务标题不能为空', '写一句孩子们能看懂的话，比如「今天心情签到」。');
      return;
    }
    const task: ClassCheckinTask = { id: `t_${Date.now()}`, title, date: newDate.trim() || '今天', joined: 0 };
    const next = [task, ...tasks];
    setTasks(next);
    storage.set(K_TASKS, next);
    setNewTitle('');
    setNewDate('');
    Alert.alert('已发布', `「${task.title}」已推送到班级任务列表`);
  };

  if (!authed) {
    return (
      <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
        <View style={styles.pad}>
          <PageHeader title="教师端" onBack={() => router.back()} />
        </View>
        <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]}>
          <Card style={{ alignItems: 'center', paddingVertical: SPACING.xxl }}>
            <Text style={{ fontSize: 38 }}>🧑‍🏫</Text>
            <Text style={[ts.title3, { color: t.ink, marginTop: SPACING.sm }]}>班级看板入口</Text>
            <Text style={[ts.footnote, { color: t.inkSoft, marginTop: 6, textAlign: 'center', lineHeight: (ts.footnote.lineHeight ?? 16) + 5 }]}>
              教师端只看到班级整体聚合数据，{'\n'}不会定位到任何单个学生。
            </Text>
            <TextInput
              value={code}
              onChangeText={(v) => setCode(v.toUpperCase())}
              placeholder="输入教师演示码"
              placeholderTextColor={t.inkTertiary}
              autoCapitalize="characters"
              onSubmitEditing={() => (code.trim().toUpperCase() === 'TEACHER' ? setAuthed(true) : Alert.alert('演示码不正确', '当前体验版演示码为 TEACHER'))}
              style={[styles.codeInput, ts.body, { backgroundColor: t.surfaceAlt, color: t.ink }]}
            />
            <PrimaryButton
              label="进入看板"
              onPress={() => (code.trim().toUpperCase() === 'TEACHER' ? setAuthed(true) : Alert.alert('演示码不正确', '当前体验版演示码为 TEACHER'))}
              style={{ marginTop: SPACING.md, alignSelf: 'stretch' }}
            />
            <Text style={[ts.caption2, { color: t.inkTertiary, marginTop: SPACING.md }]}>体验版说明：真实班级绑定需接入学校账号体系后开放</Text>
          </Card>
        </ScrollView>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <View style={styles.pad}>
        <PageHeader title="班级看板 · 三年级 2 班" onBack={() => router.back()} right={<Pressable hitSlop={8} onPress={() => setAuthed(false)} style={styles.exitBtn}><Text style={[ts.footnote, { color: t.accentDeep }]}>退出</Text></Pressable>} />
      </View>
      <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]} keyboardShouldPersistTaps="handled">
        <Card style={{ flexDirection: 'row', alignItems: 'center', gap: SPACING.md }}>
          <Text style={{ fontSize: 34 }}>{needCare / total > 0.25 ? '🌥️' : sunny / total > 0.6 ? '☀️' : '⛅'}</Text>
          <View style={{ flex: 1 }}>
            <Text style={[ts.subheadline, { color: t.ink, fontWeight: '600' }]}>今日班级情绪天气</Text>
            <Text style={[ts.caption, { color: t.inkSoft, marginTop: 3 }]}>
              阳光面 {sunny} 人 · 需要关注 {needCare} 人（共 {total} 人参与统计）
            </Text>
          </View>
        </Card>

        <SectionTitle title="情绪分布（匿名聚合）" right={<Text style={[ts.caption2, { color: t.inkTertiary }]}>不展示个体</Text>} />
        <Card>
          <MiniBars data={classMood} />
        </Card>

        <SectionTitle title="发布打卡任务" />
        <Card style={{ gap: SPACING.sm }}>
          <TextInput
            value={newTitle}
            onChangeText={setNewTitle}
            placeholder="任务标题，如：给同桌写一句感谢"
            placeholderTextColor={t.inkTertiary}
            maxLength={30}
            style={[styles.input, ts.body, { backgroundColor: t.surfaceAlt, color: t.ink }]}
          />
          <TextInput
            value={newDate}
            onChangeText={setNewDate}
            placeholder="日期，如：周五（留空默认今天）"
            placeholderTextColor={t.inkTertiary}
            maxLength={10}
            style={[styles.input, ts.body, { backgroundColor: t.surfaceAlt, color: t.ink }]}
          />
          <PrimaryButton label="📣 发布到班级" onPress={publish} />
        </Card>

        <SectionTitle title={`任务列表 · ${tasks.length}`} />
        <Card style={{ paddingVertical: SPACING.xs }}>
          {tasks.map((task, idx) => (
            <View key={task.id}>
              <View style={styles.taskRow}>
                <View style={{ flex: 1 }}>
                  <Text style={[ts.subheadline, { color: t.ink, fontWeight: '600' }]} numberOfLines={1}>{task.title}</Text>
                  <Text style={[ts.caption, { color: t.inkSoft, marginTop: 2 }]}>{task.date} · 已报名 {task.joined} 人</Text>
                </View>
                <Pressable
                  hitSlop={8}
                  onPress={() => {
                    const next = tasks.map((x) => (x.id === task.id ? { ...x, joined: x.joined + 1 } : x));
                    setTasks(next);
                    storage.set(K_TASKS, next);
                  }}
                  style={({ pressed }) => [styles.joinBtn, { backgroundColor: t.accent }, pressed && { opacity: 0.85 }]}
                >
                  <Text style={[ts.caption, { color: t.onAccent, fontWeight: '700' }]}>+1 报名</Text>
                </Pressable>
              </View>
              {idx < tasks.length - 1 && <View style={[styles.sep, { backgroundColor: t.line, marginLeft: SPACING.lg }]} />}
            </View>
          ))}
        </Card>

        <Text style={[ts.caption2, { color: t.inkTertiary, textAlign: 'center', marginTop: SPACING.lg, lineHeight: (ts.caption2.lineHeight ?? 14) + 5 }]}>
          当班级「低落/烦躁」占比连续三天超过 30%，{'\n'}系统会建议安排一次集体呼吸练习或班会话题。
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  body: { padding: SPACING.lg, paddingTop: SPACING.xs },
  exitBtn: { minWidth: 44, minHeight: 44, alignItems: 'center', justifyContent: 'center' },
  codeInput: { borderRadius: RADIUS.control, borderWidth: 1, borderColor: 'transparent', paddingHorizontal: SPACING.lg, minHeight: 50, letterSpacing: 3, fontWeight: '700', marginTop: SPACING.lg, alignSelf: 'stretch', textAlign: 'center' },
  input: { borderRadius: RADIUS.control, borderWidth: 1, borderColor: 'transparent', paddingHorizontal: SPACING.md, minHeight: 48 },
  taskRow: { flexDirection: 'row', alignItems: 'center', minHeight: 58, paddingVertical: 10, gap: SPACING.md },
  joinBtn: { borderRadius: RADIUS.pill, paddingHorizontal: SPACING.md, paddingVertical: 8, minWidth: 64, alignItems: 'center' },
  sep: { height: StyleSheet.hairlineWidth },
});
