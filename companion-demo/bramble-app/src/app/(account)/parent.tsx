// 家长端 · 关怀周报（演示码 PARENT，错 3 次锁 60 秒）
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { Card, MiniBars, PageHeader, PrimaryButton, RingProgress, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { RADIUS, SPACING } from '@/theme';
import { storage } from '@/utils/storage';

const K_LOCK = 'bb_parent_lock_v1';
const K_FAILS = 'bb_parent_fails_v1';
const K_PREFS = 'bb_parent_prefs_v1';

interface Prefs {
  screenTime: boolean;
  quietHours: boolean;
}

export default function ParentPage() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { diaries, streak, stats } = useAppState();
  const tabBarSpace = useTabBarSpace();

  const [code, setCode] = useState('');
  const [authed, setAuthed] = useState(false);
  const [fails, setFails] = useState(() => storage.get<number>(K_FAILS, 0));
  const [lockUntil, setLockUntil] = useState(() => storage.get<number>(K_LOCK, 0));
  const [nowTick, setNowTick] = useState(Date.now());
  const [prefs, setPrefs] = useState<Prefs>(() => storage.get<Prefs>(K_PREFS, { screenTime: true, quietHours: false }));
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // 锁定倒计时
  useEffect(() => {
    if (lockUntil > Date.now()) {
      timerRef.current = setInterval(() => setNowTick(Date.now()), 1000);
      return () => {
        if (timerRef.current) clearInterval(timerRef.current);
      };
    }
  }, [lockUntil]);

  const locked = lockUntil > nowTick;
  const remainSec = Math.max(0, Math.ceil((lockUntil - nowTick) / 1000));

  const monthDiaries = useMemo(() => {
    const prefix = new Date().toISOString().slice(0, 7);
    return diaries.filter((d) => d.date.startsWith(prefix));
  }, [diaries]);

  const moodBars = useMemo(() => {
    const map: Record<string, number> = {};
    monthDiaries.forEach((d) => (map[d.mood] = (map[d.mood] ?? 0) + 1));
    return [
      { label: '开心', value: map.happy ?? 0 },
      { label: '平静', value: map.calm ?? 0 },
      { label: '好奇', value: map.curious ?? 0 },
      { label: '疲惫', value: map.tired ?? 0 },
      { label: '低落', value: map.sad ?? 0 },
      { label: '烦躁', value: map.angry ?? 0 },
    ];
  }, [monthDiaries]);

  const submit = () => {
    if (locked) return;
    const v = code.trim().toUpperCase();
    if (v === 'PARENT') {
      setAuthed(true);
      setFails(0);
      storage.set(K_FAILS, 0);
      return;
    }
    const nf = fails + 1;
    setFails(nf);
    storage.set(K_FAILS, nf);
    if (nf >= 3) {
      const until = Date.now() + 60_000;
      setLockUntil(until);
      storage.set(K_LOCK, until);
      setCode('');
      Alert.alert('入口已临时锁定', '演示码连续输错 3 次，请 60 秒后再试。');
      setFails(0);
      storage.set(K_FAILS, 0);
    } else {
      Alert.alert('演示码不正确', `再试 ${3 - nf} 次后将锁定 60 秒。（演示码：PARENT）`);
    }
  };

  const togglePref = (key: keyof Prefs) => {
    const next = { ...prefs, [key]: !prefs[key] };
    setPrefs(next);
    storage.set(K_PREFS, next);
  };

  if (!authed) {
    return (
      <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
        <View style={styles.pad}>
          <PageHeader title="家长端" onBack={() => router.back()} />
        </View>
        <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]}>
          <Card style={{ alignItems: 'center', paddingVertical: SPACING.xxl }}>
            <Text style={{ fontSize: 38 }}>👨‍👩‍👧</Text>
            <Text style={[ts.title3, { color: t.ink, marginTop: SPACING.sm }]}>关怀周报入口</Text>
            <Text style={[ts.footnote, { color: t.inkSoft, marginTop: 6, textAlign: 'center', lineHeight: (ts.footnote.lineHeight ?? 16) + 5 }]}>
              这里只呈现孩子的整体状态趋势，{'\n'}不会展示日记与悄悄话的具体内容。
            </Text>
            <TextInput
              value={code}
              onChangeText={(v) => setCode(v.toUpperCase())}
              placeholder="输入家长演示码"
              placeholderTextColor={t.inkTertiary}
              autoCapitalize="characters"
              editable={!locked}
              onSubmitEditing={submit}
              style={[styles.codeInput, ts.body, { backgroundColor: t.surfaceAlt, color: t.ink, opacity: locked ? 0.5 : 1 }]}
            />
            {locked ? (
              <Text style={[ts.callout, { color: t.berry, fontWeight: '600', marginTop: SPACING.md }]}>🔒 已锁定，{remainSec} 秒后可重试</Text>
            ) : (
              <PrimaryButton label="进入周报" onPress={submit} style={{ marginTop: SPACING.md, alignSelf: 'stretch' }} />
            )}
            <Text style={[ts.caption2, { color: t.inkTertiary, marginTop: SPACING.md, textAlign: 'center' }]}>体验版说明：真实家长绑定需接入账号体系后开放，当前演示码为 PARENT</Text>
          </Card>
        </ScrollView>
      </SafeAreaView>
    );
  }

  const weekRate = Math.min(100, Math.round((streak.days / 7) * 100));

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <View style={styles.pad}>
        <PageHeader title="关怀周报" onBack={() => router.back()} right={<Pressable hitSlop={8} onPress={() => setAuthed(false)} style={styles.exitBtn}><Text style={[ts.footnote, { color: t.accentDeep }]}>退出</Text></Pressable>} />
      </View>
      <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]}>
        <Card style={{ flexDirection: 'row', alignItems: 'center', gap: SPACING.lg }}>
          <RingProgress progress={weekRate / 100} size={72}>
            <Text style={[ts.callout, { color: t.ink, fontWeight: '700' }]}>{weekRate}%</Text>
          </RingProgress>
          <View style={{ flex: 1 }}>
            <Text style={[ts.subheadline, { color: t.ink, fontWeight: '600' }]}>本周孩子主动记录了 {monthDiaries.length} 篇心情</Text>
            <Text style={[ts.caption, { color: t.inkSoft, marginTop: 4, lineHeight: (ts.caption.lineHeight ?? 16) + 3 }]}>连续使用 {streak.days} 天 · 完成呼吸练习 {stats.breathDone} 次 · 送出加油刺 {stats.cheersSent} 次</Text>
          </View>
        </Card>

        <SectionTitle title="本月情绪分布" right={<Text style={[ts.caption, { color: t.inkTertiary }]}>仅统计次数</Text>} />
        <Card>
          <MiniBars data={moodBars} />
          {moodBars.every((b) => b.value === 0) && <Text style={[ts.footnote, { color: t.inkSoft, marginTop: SPACING.sm }]}>本月暂无记录</Text>}
        </Card>

        <SectionTitle title="亲子任务" />
        <Card>
          <Text style={[ts.subheadline, { color: t.ink, fontWeight: '600' }]}>🫧 本周任务：和孩子一起做一次 3-4 呼吸练习</Text>
          <Text style={[ts.footnote, { color: t.inkSoft, marginTop: 4, lineHeight: (ts.footnote.lineHeight ?? 16) + 4 }]}>打开乐园首页 →「呼吸小窝」→ 跟着圆点吸 3 秒、呼 4 秒，一起做 4 轮刚好一分钟。</Text>
        </Card>

        <SectionTitle title="关怀开关" />
        <Card style={{ paddingVertical: SPACING.xs }}>
          <View style={styles.switchRow}>
            <View style={{ flex: 1 }}>
              <Text style={[ts.body, { color: t.ink }]}>使用时长提醒</Text>
              <Text style={[ts.caption, { color: t.inkSoft, marginTop: 2 }]}>连续使用 40 分钟后，小棘会建议孩子去窗边看看</Text>
            </View>
            <Switch value={prefs.screenTime} onValueChange={() => togglePref('screenTime')} trackColor={{ false: t.line, true: t.accent }} />
          </View>
          <View style={[styles.switchRow, styles.switchSep, { borderTopColor: t.line }]}>
            <View style={{ flex: 1 }}>
              <Text style={[ts.body, { color: t.ink }]}>安静时段（22:00-7:00）</Text>
              <Text style={[ts.caption, { color: t.inkSoft, marginTop: 2 }]}>夜间不弹出活动推送，只保留呼吸白噪音</Text>
            </View>
            <Switch value={prefs.quietHours} onValueChange={() => togglePref('quietHours')} trackColor={{ false: t.line, true: t.accent }} />
          </View>
        </Card>

        <Text style={[ts.caption2, { color: t.inkTertiary, textAlign: 'center', marginTop: SPACING.lg, lineHeight: (ts.caption2.lineHeight ?? 14) + 5 }]}>
          隐私承诺：家长端永远看不到日记文字与悄悄话内容，{'\n'}只呈现趋势与完成情况。若出现危机信号，App 会直接建议联系专业渠道。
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
  switchRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: SPACING.md, gap: SPACING.md },
  switchSep: { borderTopWidth: StyleSheet.hairlineWidth },
});
