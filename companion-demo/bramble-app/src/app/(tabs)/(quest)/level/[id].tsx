// 关卡详情页：单人关（答题结算星级）/ 合作关（小队进度 + 加油刺）
import React, { useMemo, useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { Card, PageHeader, PrimaryButton, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { LEVELS, SQUAD_MEMBERS } from '@/data/static';
import { RADIUS, SPACING } from '@/theme';
import { loadLevelProgress, saveLevelProgress } from '../index';

const QUEST_BANK: Record<string, { q: string; options: string[]; answer: number }[]> = {
  l1: [
    { q: '「心里一股火往上冒」最接近哪种情绪？', options: ['开心', '愤怒', '平静'], answer: 1 },
    { q: '「翻来覆去睡不着，因为明天郊游」是？', options: ['期待', '悲伤', '疲惫'], answer: 0 },
    { q: '「听着雨声什么也不想干，静静的」更像？', options: ['烦躁', '平静', '好奇'], answer: 1 },
  ],
  l2: [
    { q: '拼图第一块：小棘的眼睛朝哪边看？', options: ['左', '右', '中间'], answer: 2 },
    { q: '拼图第二块：它怀里抱着什么？', options: ['橡果', '蘑菇', '围巾'], answer: 0 },
    { q: '拼图第三块：背景里有什么？', options: ['雪', '萤火虫', '星星'], answer: 1 },
  ],
  l3: [
    { q: '按强度从低到高排：微恼 / 暴怒 / 不爽', options: ['微恼→不爽→暴怒', '暴怒→不爽→微恼', '不爽→微恼→暴怒'], answer: 0 },
    { q: '「有点失落」和「心被掏空」哪个情绪更深？', options: ['前者', '后者', '一样深'], answer: 1 },
    { q: '情绪温度计到红色区时，先做什么最好？', options: ['立刻找人评理', '深呼吸离开现场', '憋着不说'], answer: 1 },
  ],
  l4: [
    { q: '晨间三件事的正确顺序？', options: ['喝水→拉伸→列计划', '刷手机→赖床→赶路', '列计划→喝咖啡→熬夜'], answer: 0 },
    { q: '哪个是「微习惯」？', options: ['每天跑 10 公里', '每天读 2 页书', '每周大扫除'], answer: 1 },
    { q: '好习惯断了两天怎么办？', options: ['从头开始不自责', '彻底放弃', '加倍惩罚自己'], answer: 0 },
  ],
  l5: [
    { q: '对话里哪句是健康建议？', options: ['再熬一小时就睡', '起来接杯水吧', '奶茶续命'], answer: 1 },
    { q: '久坐一小时的合理反应？', options: ['站起来走两分钟', '继续坐着', '换个姿势继续'], answer: 0 },
    { q: '小棘提醒你喝水，你会？', options: ['关掉提醒', '喝一口并谢谢它', '假装没看见'], answer: 1 },
  ],
  l8: [
    { q: '呼吸练习的节奏是？', options: ['3 秒进 4 秒出', '1 秒进 1 秒出', '随便喘'], answer: 0 },
    { q: '徽章的作用是什么？', options: ['排名攀比', '记录成长', '兑换现金'], answer: 1 },
    { q: '朋友卡在合作关卡，你应该？', options: ['替他玩', '送根加油刺', '取消组队'], answer: 1 },
  ],
};

export default function LevelDetail() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const params = useLocalSearchParams<{ id: string }>();
  const level = LEVELS.find((l) => l.id === params.id);
  const { bumpStat, stats } = useAppState();
  const [progress, setProgress] = useState(() => loadLevelProgress());

  const [qIndex, setQIndex] = useState(0);
  const [correct, setCorrect] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [settled, setSettled] = useState(false);
  const [cheeredIds, setCheeredIds] = useState<string[]>([]);
  const tabBarSpace = useTabBarSpace();

  const stars = level ? progress[level.id]?.stars ?? 0 : 0;

  const coopDone = useMemo(() => cheeredIds.length >= 1 && stats.coopDone >= 0, [cheeredIds, stats.coopDone]);

  if (!level) {
    return (
      <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top', 'bottom']}>
        <View style={styles.pad}><PageHeader title="关卡" onBack={() => router.back()} /></View>
        <Text style={[ts.callout, { color: t.inkSoft, textAlign: 'center', marginTop: 60 }]}>这个关卡不存在～</Text>
      </SafeAreaView>
    );
  }

  const finishSolo = (finalCorrect: number) => {
    const earned = finalCorrect >= 3 ? 3 : finalCorrect >= 2 ? 2 : 1;
    const next = { ...progress, [level.id]: { stars: Math.max(stars, earned) } };
    setProgress(next);
    saveLevelProgress(next);
    setSettled(true);
  };

  const answer = (i: number) => {
    if (picked !== null) return;
    setPicked(i);
    const bank = QUEST_BANK[level.id] ?? [];
    const ok = i === bank[qIndex]?.answer;
    const newCorrect = correct + (ok ? 1 : 0);
    setTimeout(() => {
      setPicked(null);
      if (qIndex + 1 >= bank.length) {
        setCorrect(newCorrect);
        finishSolo(newCorrect);
      } else {
        setCorrect(newCorrect);
        setQIndex(qIndex + 1);
      }
    }, 700);
  };

  const sendCheer = (memberId: string) => {
    if (cheeredIds.includes(memberId)) return;
    setCheeredIds((prev) => [...prev, memberId]);
    bumpStat({ cheersSent: stats.cheersSent + 1 });
  };

  const completeCoop = () => {
    if (cheeredIds.length === 0) {
      Alert.alert('还差一步', '先给队友送出一根加油刺吧～');
      return;
    }
    const next = { ...progress, [level.id]: { stars: Math.max(stars, 3) } };
    setProgress(next);
    saveLevelProgress(next);
    bumpStat({ coopDone: stats.coopDone + 1 });
    setSettled(true);
  };

  const bank = QUEST_BANK[level.id] ?? [];

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <View style={styles.pad}>
        <PageHeader title={level.title} onBack={() => router.back()} />
      </View>
      <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]}>
        <Card style={{ flexDirection: 'row', alignItems: 'center', gap: SPACING.md }}>
          <Text style={styles.typeEmoji}>{level.type === 'coop' ? '👥' : '🌲'}</Text>
          <View style={{ flex: 1 }}>
            <Text style={[ts.subheadline, { color: t.ink, fontWeight: '600' }]}>{level.desc}</Text>
            <Text style={[ts.caption, { color: t.inkSoft, marginTop: 2 }]}>
              {level.type === 'coop' ? '合作关卡 · 全员完成才结算' : `单人挑战 · 当前 ⭐${stars}`}
            </Text>
          </View>
        </Card>

        {/* ── 单人关 ── */}
        {level.type === 'solo' && !settled && (
          <Card style={{ marginTop: SPACING.md }}>
            <Text style={[ts.caption, { color: t.inkTertiary }]}>第 {qIndex + 1} / {bank.length} 题</Text>
            <Text style={[ts.title3, { color: t.ink, marginTop: 6, lineHeight: (ts.title3.lineHeight ?? 24) + 2 }]}>{bank[qIndex].q}</Text>
            <View style={{ marginTop: SPACING.md, gap: SPACING.sm }}>
              {bank[qIndex].options.map((opt, i) => {
                const isRight = i === bank[qIndex].answer;
                const showRight = picked !== null && isRight;
                const showWrong = picked === i && !isRight;
                return (
                  <Pressable
                    key={opt}
                    onPress={() => answer(i)}
                    style={({ pressed }) => [
                      styles.opt,
                      { borderColor: showRight ? t.accent : showWrong ? t.berry : t.line, backgroundColor: showRight ? '#DDEBD2' : showWrong ? '#F5DCD8' : t.surfaceAlt },
                      pressed && picked === null && { opacity: 0.85 },
                    ]}
                  >
                    <Text style={[ts.body, { color: t.ink }]}>{opt}</Text>
                  </Pressable>
                );
              })}
            </View>
          </Card>
        )}
        {level.type === 'solo' && settled && (
          <ResultStars stars={progress[level.id]?.stars ?? 1} onBack={() => router.back()} />
        )}

        {/* ── 合作关 ── */}
        {level.type === 'coop' && !settled && (
          <>
            <SectionTitle title="小队成员进度" />
            {SQUAD_MEMBERS.map((mm) => (
              <Card key={mm.id} style={styles.memberCard}>
                <Text style={styles.memberEmoji}>{mm.emoji}</Text>
                <View style={{ flex: 1 }}>
                  <Text style={[ts.subheadline, { color: t.ink }]} numberOfLines={1}>{mm.name}　收到 {mm.cheersReceived + (cheeredIds.includes(mm.id) ? 1 : 0)} 根加油刺</Text>
                  <View style={[styles.track, { backgroundColor: t.surfaceAlt }]}>
                    <View style={[styles.fill, { width: `${mm.progress}%`, backgroundColor: t.accent }]} />
                  </View>
                </View>
                <Pressable
                  onPress={() => sendCheer(mm.id)}
                  style={({ pressed }) => [styles.cheerBtn, { backgroundColor: cheeredIds.includes(mm.id) ? t.gold : t.berry }, pressed && { transform: [{ scale: 0.94 }] }]}
                >
                  <Text style={[ts.caption2, { color: t.onAccent, fontWeight: '700' }]}>{cheeredIds.includes(mm.id) ? '已送 ✓' : '加油刺 💌'}</Text>
                </Pressable>
              </Card>
            ))}
            <PrimaryButton label="全队打卡完成，结算！" onPress={completeCoop} style={{ marginTop: SPACING.md }} disabled={!coopDone} />
            <Text style={[ts.caption2, { color: t.inkTertiary, marginTop: SPACING.sm, textAlign: 'center' }]}>演示说明：真实联机与队友状态同步将在接入云端后开放</Text>
          </>
        )}
        {level.type === 'coop' && settled && <ResultStars stars={3} coop onBack={() => router.back()} />}
      </ScrollView>
    </SafeAreaView>
  );
}

function ResultStars({ stars, coop, onBack }: { stars: number; coop?: boolean; onBack: () => void }) {
  const t = useThemeTokens();
  const ts = useTextSet();
  return (
    <Card style={{ alignItems: 'center', paddingVertical: SPACING.xxl, marginTop: SPACING.md }}>
      <Text style={{ fontSize: 40 }}>{coop ? '🎊' : '⭐'}</Text>
      <View style={{ flexDirection: 'row', marginVertical: SPACING.md, gap: 8 }}>
        {[1, 2, 3].map((s) => (
          <Text key={s} style={{ fontSize: 30, color: s <= stars ? '#E3A93C' : t.line }}>★</Text>
        ))}
      </View>
      <Text style={[ts.title3, { color: t.ink }]}>{coop ? '小队协作成功！' : `通关！获得 ${stars} 星`}</Text>
      <Text style={[ts.footnote, { color: t.inkSoft, marginTop: 6, textAlign: 'center', lineHeight: (ts.footnote.lineHeight ?? 16) + 4 }]}>
        {coop ? '一个人走得快，一群人走得暖。' : '森林的星星掉进了你的口袋。'}
      </Text>
      <PrimaryButton label="返回地图" onPress={onBack} style={{ marginTop: SPACING.lg, alignSelf: 'stretch' }} />
    </Card>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  body: { padding: SPACING.lg, paddingTop: SPACING.xs },
  typeEmoji: { fontSize: 30 },
  opt: { borderRadius: RADIUS.control, borderWidth: 1.5, minHeight: 50, paddingVertical: SPACING.sm, paddingHorizontal: SPACING.md, justifyContent: 'center' },
  memberCard: { flexDirection: 'row', alignItems: 'center', marginBottom: SPACING.sm, gap: SPACING.md },
  memberEmoji: { fontSize: 24 },
  track: { height: 8, borderRadius: 4, marginTop: 6, overflow: 'hidden' },
  fill: { height: 8, borderRadius: 4 },
  cheerBtn: { borderRadius: RADIUS.pill, paddingHorizontal: 10, paddingVertical: 7, minWidth: 64, alignItems: 'center' },
});
