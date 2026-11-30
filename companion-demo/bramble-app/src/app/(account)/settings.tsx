// 设置页：版本切换 / 外观与字号 / 动效开关 / 昵称头像 / 数据导出清单 / 删除账号
import React, { useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { Card, ListCell, PageHeader, PrimaryButton, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { RADIUS, SPACING } from '@/theme';
import type { Appearance } from '@/types';

const APPEARANCE_OPTS: { key: Appearance; label: string; sub: string }[] = [
  { key: 'system', label: '跟随系统', sub: '随 iOS 浅色/深色自动切换' },
  { key: 'light', label: '浅色', sub: '始终使用森林晨光配色' },
  { key: 'dark', label: '深色', sub: '暮色护眼，夜间更柔和' },
];

const TYPE_OPTS = [
  { steps: 0, label: '标准' },
  { steps: 1, label: '加大' },
  { steps: 2, label: '更大' },
  { steps: 3, label: '最大' },
];

export default function SettingsPage() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const {
    appVersion, setAppVersion, profile, setProfile, motionOn, setMotionOn,
    appearance, setAppearance, extraTypeSteps, setExtraTypeSteps,
    reduceTransparency, setReduceTransparency,
    diaries, voices, todos, chats, badges, resetAll,
  } = useAppState();

  const [nick, setNick] = useState(profile.nickname);
  const [holdCount, setHoldCount] = useState(0);
  const tabBarSpace = useTabBarSpace();

  const saveNick = () => {
    const v = nick.trim();
    if (!v) {
      Alert.alert('昵称不能为空', '给自己起个名字吧～');
      return;
    }
    setProfile({ ...profile, nickname: v.slice(0, 12) });
    Alert.alert('已保存', '昵称已更新');
  };

  const switchVersion = (target: 'teen' | 'adult') => {
    if (target === appVersion) return;
    Alert.alert(
      target === 'adult' ? '切换到成人版？' : '切换到青少年版？',
      target === 'adult'
        ? '成人版将换成暮林紫棕氛围，对话进入「耳机悄悄话模式」。所有记录会保留。'
        : '青少年版是奶油米色+苔藓绿的森林手账氛围，并开放家长端/教师端入口。',
      [
        { text: '取消', style: 'cancel' },
        { text: '确认切换', onPress: () => setAppVersion(target) },
      ],
    );
  };

  const exportList = [
    { name: '心情日记', count: `${diaries.length} 篇` },
    { name: '悄悄话（仅时长记录）', count: `${voices.length} 条` },
    { name: '待办清单', count: `${todos.length} 条` },
    { name: '与小棘的对话', count: `${chats.length} 条` },
    { name: '徽章', count: `${Object.values(badges).filter((b) => b.earnedAt).length} 枚` },
  ];

  const doExport = () => {
    Alert.alert('体验版说明', '当前为纯前端体验版，数据保存在本机。真实导出（JSON/CSV 文件）将在接入存储后开放。以下是本机数据概览：\n\n' + exportList.map((x) => `· ${x.name}：${x.count}`).join('\n'));
  };

  const deleteAccount = () => {
    Alert.alert(
      '删除全部数据？',
      '这会清空这台设备上的日记、悄悄话、对话、徽章与待办，且无法恢复。小棘会把一切留在森林里。',
      [
        { text: '再想想', style: 'cancel' },
        {
          text: '长按下方按钮确认',
          style: 'destructive',
          onPress: () => {
            // 二次确认：需要用户再次点击红色按钮
            setHoldCount(1);
          },
        },
      ],
    );
  };

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <View style={styles.pad}>
        <PageHeader title="设置" onBack={() => router.back()} />
      </View>
      <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]} keyboardShouldPersistTaps="handled">
        <SectionTitle title="App 版本" right={<Text style={[ts.caption, { color: t.inkTertiary }]}>切换氛围与功能</Text>} />
        <Card style={{ paddingVertical: SPACING.xs }}>
          {(['teen', 'adult'] as const).map((v, idx) => (
            <ListCell
              key={v}
              icon={<Text style={{ fontSize: 15 }}>{v === 'teen' ? '🌿' : '🌙'}</Text>}
              iconColor={v === 'teen' ? '#7FA65A33' : '#8B6FA833'}
              title={`${v === 'teen' ? '青少年版' : '成人版'}${appVersion === v ? ' · 使用中' : ''}`}
              subtitle={v === 'teen' ? '外放陪伴 · 家校合作 · 关怀支持' : '耳机悄悄话 · 职场压力 · 深夜电台'}
              accessory="checkmark"
              selected={appVersion === v}
              showSeparator={idx === 0}
              onPress={() => switchVersion(v)}
            />
          ))}
        </Card>

        <SectionTitle title="外观" />
        <Card style={{ paddingVertical: SPACING.xs }}>
          {APPEARANCE_OPTS.map((o, idx) => (
            <ListCell
              key={o.key}
              icon={<Text style={{ fontSize: 15 }}>{o.key === 'system' ? '🌗' : o.key === 'light' ? '☀️' : '🌙'}</Text>}
              iconColor={t.accent + '2E'}
              title={o.label}
              subtitle={o.sub}
              accessory="checkmark"
              selected={appearance === o.key}
              showSeparator={idx < APPEARANCE_OPTS.length - 1}
              onPress={() => setAppearance(o.key)}
            />
          ))}
        </Card>

        <SectionTitle title="字号" right={<Text style={[ts.caption, { color: t.inkTertiary }]}>在系统字号基础上再加大</Text>} />
        <Card>
          <View style={styles.typeRow}>
            {TYPE_OPTS.map((o) => {
              const active = extraTypeSteps === o.steps;
              return (
                <Pressable
                  key={o.steps}
                  onPress={() => setExtraTypeSteps(o.steps)}
                  style={({ pressed }) => [
                    styles.typeOpt,
                    { backgroundColor: active ? t.accentDeep : t.surfaceAlt, opacity: pressed ? 0.8 : 1 },
                  ]}
                >
                  <Text style={[ts.caption, { color: active ? t.onAccent : t.ink, fontWeight: active ? '700' : '400', textAlign: 'center' }]}>{o.label}</Text>
                </Pressable>
              );
            })}
          </View>
          <Text style={[ts.caption2, { color: t.inkTertiary, marginTop: SPACING.sm }]}>也可在 iOS「设置 → 显示与亮度 → 文字大小」中全局调整，App 会自动跟随。</Text>
        </Card>

        <SectionTitle title="个人资料" />
        <Card>
          <Text style={[ts.footnote, { color: t.inkTertiary, marginBottom: SPACING.sm }]}>昵称</Text>
          <View style={{ flexDirection: 'row', gap: SPACING.sm }}>
            <TextInput
              value={nick}
              onChangeText={setNick}
              maxLength={12}
              placeholder="你的昵称"
              placeholderTextColor={t.inkTertiary}
              style={[styles.input, ts.body, { backgroundColor: t.surfaceAlt, color: t.ink, flex: 1 }]}
            />
            <PrimaryButton label="保存" onPress={saveNick} />
          </View>
          <Text style={[ts.caption2, { color: t.inkTertiary, marginTop: SPACING.sm }]}>头像可在「个人资料」页轻触更换</Text>
        </Card>

        <SectionTitle title="体验偏好" />
        <Card>
          <View style={styles.swRow}>
            <View style={{ flex: 1 }}>
              <Text style={[ts.body, { color: t.ink }]}>呼吸动效</Text>
              <Text style={[ts.caption, { color: t.inkSoft, marginTop: 2 }]}>全局 3 秒进、4 秒出的呼吸节奏；关闭后界面保持静态</Text>
            </View>
            <Switch value={motionOn} onValueChange={setMotionOn} trackColor={{ false: t.line, true: t.accent }} />
          </View>
          <View style={[styles.swRow, { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: t.line }]}>
            <View style={{ flex: 1 }}>
              <Text style={[ts.body, { color: t.ink }]}>降低透明度</Text>
              <Text style={[ts.caption, { color: t.inkSoft, marginTop: 2 }]}>液态玻璃导航与按钮改为实心表面，文字更清晰（对齐 iOS 辅助功能）</Text>
            </View>
            <Switch value={reduceTransparency} onValueChange={setReduceTransparency} trackColor={{ false: t.line, true: t.accent }} />
          </View>
        </Card>

        <SectionTitle title="数据管理" />
        <Card>
          <Text style={[ts.footnote, { color: t.inkSoft, lineHeight: (ts.footnote.lineHeight ?? 16) + 4, marginBottom: SPACING.md }]}>
            所有数据只存在这台手机里，不上传服务器。体验版可先查看数据概览。
          </Text>
          <PrimaryButton label="📦 查看导出数据概览" variant="bordered" onPress={doExport} />
        </Card>

        <SectionTitle title="危险区" />
        <Card style={{ borderWidth: 1, borderColor: t.berry + '55' }}>
          <Text style={[ts.footnote, { color: t.inkSoft, lineHeight: (ts.footnote.lineHeight ?? 16) + 4, marginBottom: SPACING.md }]}>
            删除账号会清空本机全部 BRAMBLE 数据，此操作不可撤销。
          </Text>
          {holdCount === 0 ? (
            <PrimaryButton label="删除账号并清空数据" color={t.berry} onPress={deleteAccount} />
          ) : (
            <View>
              <Text style={[ts.footnote, { color: t.berry, fontWeight: '700', marginBottom: SPACING.sm }]}>最后确认：真的要离开森林吗？</Text>
              <View style={{ flexDirection: 'row', gap: SPACING.sm }}>
                <PrimaryButton
                  label="确认删除"
                  color={t.berry}
                  onPress={() => {
                    resetAll();
                    setHoldCount(0);
                    router.replace('/version-select');
                  }}
                  style={{ flex: 1 }}
                />
                <PrimaryButton label="算了" variant="bordered" onPress={() => setHoldCount(0)} style={{ flex: 1 }} />
              </View>
            </View>
          )}
        </Card>

        <Text style={[ts.caption2, { color: t.inkTertiary, textAlign: 'center', marginTop: SPACING.xl }]}>BRAMBLE 小棘 · 体验版 v0.1.0</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  body: { padding: SPACING.lg, paddingTop: SPACING.xs },
  input: { borderRadius: RADIUS.control, borderWidth: 1, borderColor: 'transparent', paddingHorizontal: SPACING.md, minHeight: 48 },
  typeRow: { flexDirection: 'row', gap: SPACING.sm },
  typeOpt: { flex: 1, borderRadius: RADIUS.control, paddingVertical: 10, alignItems: 'center' },
  swRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: SPACING.xs, gap: SPACING.md },
});
