// 个人资料页：名片行 + 数据摘要 + ListCell 功能入口
import React, { useEffect, useState } from 'react';
import { ActionSheetIOS, ActivityIndicator, Alert, Image, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import * as ImagePicker from 'expo-image-picker';
import * as FileSystem from 'expo-file-system/legacy';
import { useAppState } from '@/state/AppState';
import { Card, GlowBackdrop, ListCell, PageHeader, PrimaryButton, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useLayoutMetrics } from '@/hooks/useLayoutMetrics';
import { BADGES } from '@/data/static';
import { RADIUS, SPACING } from '@/theme';

export default function AccountIndex() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { profile, setProfile, badges, appVersion, diaries, todos } = useAppState();
  const m = useLayoutMetrics();
  const [nick, setNick] = useState(profile.nickname);
  const [avatarBusy, setAvatarBusy] = useState(false);

  useEffect(() => setNick(profile.nickname), [profile.nickname]);

  const saveNick = () => {
    const value = nick.trim();
    if (!value) {
      Alert.alert('昵称不能为空', '给自己起个名字吧。');
      return;
    }
    setProfile({ ...profile, nickname: value.slice(0, 12) });
    Alert.alert('已保存', '昵称已更新');
  };

  const updateAvatar = async (source: 'library' | 'camera') => {
    if (avatarBusy) return;
    setAvatarBusy(true);
    try {
      const permission = source === 'camera'
        ? await ImagePicker.requestCameraPermissionsAsync()
        : await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!permission.granted) {
        Alert.alert('需要系统权限', source === 'camera' ? '请允许小棘使用摄像头后再拍摄头像。' : '请允许小棘访问照片后再选择头像。');
        return;
      }

      const options: ImagePicker.ImagePickerOptions = {
        mediaTypes: ['images'],
        allowsEditing: true,
        aspect: [1, 1],
        quality: 0.85,
      };
      const result = source === 'camera'
        ? await ImagePicker.launchCameraAsync(options)
        : await ImagePicker.launchImageLibraryAsync(options);
      if (result.canceled || result.assets.length === 0) return;

      const asset = result.assets[0];
      let avatarUri = asset.uri;
      // 选择结果通常位于临时目录，复制到 App 文档目录后才能跨启动可靠使用
      if (FileSystem.documentDirectory) {
        const directory = `${FileSystem.documentDirectory}avatars/`;
        const directoryInfo = await FileSystem.getInfoAsync(directory);
        if (!directoryInfo.exists) await FileSystem.makeDirectoryAsync(directory, { intermediates: true });
        const rawExtension = asset.fileName?.split('.').pop() ?? asset.uri.split('.').pop() ?? 'jpg';
        const extension = rawExtension.toLowerCase().replace(/[^a-z0-9]/g, '') || 'jpg';
        const destination = `${directory}avatar-${Date.now()}.${extension}`;
        await FileSystem.copyAsync({ from: asset.uri, to: destination });
        avatarUri = destination;
      }
      setProfile({ ...profile, avatarUri });
    } catch (error) {
      Alert.alert('未能更改头像', error instanceof Error ? error.message : '请稍后重试。');
    } finally {
      setAvatarBusy(false);
    }
  };

  const changeAvatar = () => {
    if (avatarBusy) return;
    if (Platform.OS === 'ios') {
      ActionSheetIOS.showActionSheetWithOptions(
        { title: '更改头像', options: ['从相册选择', '拍照', '取消'], cancelButtonIndex: 2 },
        (index) => {
          if (index === 0) void updateAvatar('library');
          if (index === 1) void updateAvatar('camera');
        },
      );
      return;
    }
    Alert.alert('更改头像', '选择图片来源', [
      { text: '从相册选择', onPress: () => void updateAvatar('library') },
      { text: '拍照', onPress: () => void updateAvatar('camera') },
      { text: '取消', style: 'cancel' },
    ]);
  };

  const earned = BADGES.filter((b) => badges[b.id]?.earnedAt).length;
  const doneTodos = todos.filter((x) => x.done).length;

  const entries: { icon: string; color: string; title: string; sub: string; href: string }[] = [
    { icon: '🏅', color: '#E3A93C', title: '徽章墙', sub: `${earned} / ${BADGES.length} 枚 · 只记录成长`, href: '/(account)/badges' },
    { icon: '📈', color: '#7FA65A', title: '我的档案', sub: '近 30 天心情曲线与词云', href: '/(account)/profile' },
    { icon: '✅', color: '#5B8DB8', title: '待办清单', sub: `已完成 ${doneTodos} 件`, href: '/(account)/todos' },
    ...(appVersion === 'teen'
      ? [
          { icon: '👨‍👩‍👧', color: '#B07CC6', title: '家长端 · 关怀周报', sub: '演示码 PARENT', href: '/(account)/parent' },
          { icon: '🧑‍🏫', color: '#C96F5A', title: '教师端 · 班级看板', sub: '演示码 TEACHER', href: '/(account)/teacher' },
        ]
      : []),
    { icon: '⚙️', color: '#8A8F98', title: '设置', sub: '版本切换 / 外观 / 动效 / 数据管理', href: '/(account)/settings' },
  ];

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <GlowBackdrop />
      <ScrollView
        contentContainerStyle={[styles.body, { paddingBottom: SPACING.xl }, m.isWide && styles.wideBody]}
        showsVerticalScrollIndicator={false}
      >
        <PageHeader title="个人资料" onBack={() => router.back()} />

        {/* 个人资料：系统相册/相机头像 + 昵称直接编辑 */}
        <Card style={{ marginTop: SPACING.md }}>
          <View style={styles.profileRow}>
            <Pressable
              onPress={changeAvatar}
              disabled={avatarBusy}
              hitSlop={6}
              style={[styles.avatar, { backgroundColor: t.surfaceAlt, borderColor: t.accent }]}
            >
              {avatarBusy ? (
                <ActivityIndicator color={t.accentDeep} />
              ) : profile.avatarUri ? (
                <Image source={{ uri: profile.avatarUri }} style={styles.avatarImage} resizeMode="cover" />
              ) : (
                <Text style={styles.avatarEmoji}>{profile.avatarEmoji}</Text>
              )}
            </Pressable>
            <View style={{ flex: 1 }}>
              <Text style={[ts.title3, { color: t.ink }]} numberOfLines={1}>{profile.nickname}</Text>
              <Text style={[ts.caption, { color: t.inkSoft, marginTop: 2 }]} numberOfLines={2}>
                {appVersion === 'teen' ? '青少年版 · 外放陪伴模式' : '成人版 · 耳机悄悄话模式'}
              </Text>
            </View>
            <View style={[styles.statBox, { backgroundColor: t.accent }]}>
              <Text style={[ts.title3, { color: t.onAccent }]}>{earned}</Text>
              <Text style={[ts.caption2, { color: t.onAccent }]}>枚徽章</Text>
            </View>
          </View>
          <PrimaryButton
            label={avatarBusy ? '正在保存头像…' : '更改头像（相册 / 拍照）'}
            variant="bordered"
            onPress={changeAvatar}
            disabled={avatarBusy}
            style={{ marginTop: SPACING.md }}
          />
          <View style={[styles.nickSection, { borderTopColor: t.line }]}>
            <Text style={[ts.footnote, { color: t.inkTertiary, marginBottom: SPACING.sm }]}>昵称</Text>
            <View style={styles.nickRow}>
              <TextInput
                value={nick}
                onChangeText={setNick}
                maxLength={12}
                placeholder="你的昵称"
                placeholderTextColor={t.inkTertiary}
                style={[styles.nickInput, ts.body, { backgroundColor: t.surfaceAlt, color: t.ink }]}
              />
              <PrimaryButton label="保存" onPress={saveNick} />
            </View>
          </View>
        </Card>

        {/* 数据摘要 */}
        <View style={styles.sumRow}>
          {[
            { n: diaries.length, l: '篇日记' },
            { n: todos.length, l: '条待办' },
            { n: earned, l: '枚徽章' },
          ].map((s) => (
            <Card key={s.l} style={styles.sumCard}>
              <Text style={[ts.title2, { color: t.accentDeep }]}>{s.n}</Text>
              <Text style={[ts.caption2, { color: t.inkSoft, marginTop: 2 }]}>{s.l}</Text>
            </Card>
          ))}
        </View>

        <SectionTitle title="探索与成长" />
        <Card style={{ paddingVertical: SPACING.xs }}>
          {entries.map((e, idx) => (
            <ListCell
              key={e.href}
              icon={<Text style={{ fontSize: 16 }}>{e.icon}</Text>}
              iconColor={e.color + '33'}
              title={e.title}
              subtitle={e.sub}
              accessory="disclosure"
              showSeparator={idx < entries.length - 1}
              onPress={() => router.push(e.href as never)}
            />
          ))}
        </Card>

        <Text style={[ts.caption2, { color: t.inkTertiary, textAlign: 'center', marginTop: SPACING.xl, lineHeight: (ts.caption2.lineHeight ?? 14) + 4 }]}>
          BRAMBLE 小棘 · 纯前端体验版{'\n'}所有数据仅保存在本机，不上传任何服务器
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  body: { padding: SPACING.lg },
  wideBody: { maxWidth: 640, width: '100%', alignSelf: 'center' },
  profileRow: { flexDirection: 'row', alignItems: 'center', gap: SPACING.md },
  avatar: { width: 56, height: 56, borderRadius: 28, borderWidth: 2, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  avatarImage: { width: 56, height: 56, borderRadius: 28 },
  avatarEmoji: { fontSize: 28 },
  nickSection: { marginTop: SPACING.lg, paddingTop: SPACING.md, borderTopWidth: StyleSheet.hairlineWidth },
  nickRow: { flexDirection: 'row', gap: SPACING.sm },
  nickInput: { flex: 1, borderRadius: RADIUS.control, paddingHorizontal: SPACING.md, minHeight: 48 },
  statBox: { minWidth: 58, paddingHorizontal: 8, paddingVertical: 6, borderRadius: RADIUS.control, alignItems: 'center' },
  sumRow: { flexDirection: 'row', marginTop: SPACING.md, gap: SPACING.sm },
  sumCard: { flex: 1, alignItems: 'center', paddingVertical: SPACING.md },
});
