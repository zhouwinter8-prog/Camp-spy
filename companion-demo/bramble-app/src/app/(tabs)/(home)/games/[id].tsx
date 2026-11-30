// 发现自我小游戏：呼吸练习 / 情绪词猜猜 / 性格小测（按路由参数分流）
import React, { useEffect, useRef, useState } from 'react';
import { Animated, Easing, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { Card, Chip, PageHeader, PrimaryButton, SectionTitle, useTextSet, useThemeTokens } from '@/components/ui';
import { useTabBarSpace } from '@/hooks/useTabBarSpace';
import { EMOTION_QUIZ, PERSONALITY_QUIZ, QUIZ_RESULT_MAP } from '@/data/static';
import { MOODS, RADIUS, SPACING, moodOf } from '@/theme';

type Phase = 'idle' | 'running' | 'done';

export default function GamesIndex() {
  const router = useRouter();
  const t = useThemeTokens();
  const ts = useTextSet();
  const { id } = useLocalSearchParams<{ id: string }>();
  const gameId = id === 'emotion' || id === 'quiz' ? id : 'breathe';
  const { bumpStat, stats, motionOn } = useAppState();
  const tabBarSpace = useTabBarSpace();

  // ── 呼吸练习状态 ──
  const [phase, setPhase] = useState<Phase>('idle');
  const [rounds, setRounds] = useState(0);
  const [hint, setHint] = useState('准备好了吗？跟着光圈呼吸');
  const scale = useRef(new Animated.Value(1)).current;
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // ── 答题状态 ──
  const [qIndex, setQIndex] = useState(0);
  const [correctCount, setCorrectCount] = useState(0);
  const [picked, setPicked] = useState<string | null>(null);
  const [finished, setFinished] = useState(false);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  const startBreath = () => {
    setPhase('running');
    setRounds(0);
    runRound(0);
  };

  const runRound = (round: number) => {
    if (round >= 4) {
      setHint('做得很好，把这份平静收进徽章里 🫧');
      setPhase('done');
      bumpStat({ breathDone: stats.breathDone + 1 });
      return;
    }
    setHint(round % 2 === 0 ? '吸气…… 3 秒' : '呼气…… 4 秒');
    const inhale = round % 2 === 0;
    if (!motionOn) {
      timerRef.current = setTimeout(() => runRound(round + 1), inhale ? 800 : 1000);
      return;
    }
    Animated.timing(scale, {
      toValue: inhale ? 1.35 : 1,
      duration: inhale ? 3000 : 4000,
      easing: Easing.inOut(Easing.sin),
      useNativeDriver: true,
    }).start(({ finished: f }) => {
      if (f) {
        if (!inhale) setRounds((r) => r + 1);
        runRound(round + 1);
      }
    });
  };

  const submitAnswer = (key: string) => {
    if (picked) return;
    setPicked(key);
    const item = EMOTION_QUIZ[qIndex];
    const ok = key === item.answer;
    if (ok) setCorrectCount((c) => c + 1);
    timerRef.current = setTimeout(() => {
      setPicked(null);
      if (qIndex + 1 >= EMOTION_QUIZ.length) {
        setFinished(true);
        bumpStat({ emotionCorrect: stats.emotionCorrect + correctCount + (ok ? 1 : 0) });
      } else {
        setQIndex((i) => i + 1);
      }
    }, 900);
  };

  const submitPersonality = (optIndex: number) => {
    if (picked) return;
    setPicked(`${optIndex}`);
    timerRef.current = setTimeout(() => {
      setPicked(null);
      if (qIndex + 1 >= PERSONALITY_QUIZ.length) {
        setFinished(true);
        bumpStat({ quizDone: stats.quizDone + 1 });
      } else {
        setQIndex((i) => i + 1);
      }
    }, 500);
  };

  const titles: Record<string, string> = { breathe: '3-4 呼吸练习', emotion: '情绪词猜猜', quiz: '性格小测' };

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: t.bgGrouped }]} edges={['top']}>
      <View style={styles.pad}>
        <PageHeader title={titles[gameId]} onBack={() => router.back()} />
      </View>
      <ScrollView contentContainerStyle={[styles.body, { paddingBottom: tabBarSpace + 16 }]}>
        {/* ── 呼吸练习 ── */}
        {gameId === 'breathe' && (
          <View style={styles.centerCol}>
            <Text style={[ts.callout, { color: t.inkSoft, fontWeight: '600', marginBottom: SPACING.xl }]}>{hint}</Text>
            <View style={styles.circleWrap}>
              <Animated.View
                style={[
                  styles.circleOuter,
                  { borderColor: t.accent, transform: [{ scale: phase === 'running' ? scale : 1 }] },
                ]}
              >
                <Text style={styles.circleEmoji}>🦔</Text>
              </Animated.View>
            </View>
            <Text style={[ts.footnote, { color: t.inkTertiary, marginBottom: SPACING.lg }]}>已完成轮次：{Math.min(rounds, 4)} / 4</Text>
            {phase !== 'running' && (
              <PrimaryButton label={phase === 'done' ? '再来一次' : '开始呼吸'} onPress={startBreath} style={{ width: 220 }} />
            )}
            {phase === 'done' && (
              <Card style={{ marginTop: SPACING.lg, alignSelf: 'stretch' }}>
                <Text style={[ts.subheadline, { color: t.ink, lineHeight: (ts.subheadline.lineHeight ?? 20) + 4 }]}>
                  三秒进、四秒出——这是小棘睡着前的节奏。焦虑的时候握住它，柔软与呼吸先于语言安抚情绪。
                </Text>
              </Card>
            )}
          </View>
        )}

        {/* ── 情绪词猜猜 ── */}
        {gameId === 'emotion' && !finished && (
          <Card>
            <Text style={[ts.caption, { color: t.inkTertiary }]}>第 {qIndex + 1} / {EMOTION_QUIZ.length} 题</Text>
            <Text style={[ts.title3, { color: t.ink, marginTop: 6, lineHeight: (ts.title3.lineHeight ?? 24) + 2 }]}>{EMOTION_QUIZ[qIndex].scene}</Text>
            <SectionTitle title="这是哪种心情？" />
            <View style={styles.optGrid}>
              {MOODS.map((mo) => {
                const isAns = mo.key === EMOTION_QUIZ[qIndex].answer;
                const showRight = picked !== null && isAns;
                const showWrong = picked === mo.key && !isAns;
                return (
                  <Pressable
                    key={mo.key}
                    onPress={() => submitAnswer(mo.key)}
                    style={({ pressed }) => [
                      styles.optCell,
                      { backgroundColor: t.surfaceAlt },
                      showRight && { backgroundColor: '#DDEBD2', borderColor: '#7FA05C' },
                      showWrong && { backgroundColor: '#F5DCD8', borderColor: '#D96A5B' },
                      pressed && !picked && { transform: [{ scale: 0.97 }] },
                    ]}
                  >
                    <Text style={styles.optEmoji}>{mo.emoji}</Text>
                    <Text style={[ts.caption, { color: t.ink, fontWeight: '600' }]}>{mo.label}</Text>
                    {showRight && <Text style={[styles.mark, { color: t.accentDeep }]}>✓</Text>}
                    {showWrong && <Text style={[styles.mark, { color: '#D96A5B' }]}>✗</Text>}
                  </Pressable>
                );
              })}
            </View>
            {picked && (
              <Text style={[ts.footnote, { color: picked === EMOTION_QUIZ[qIndex].answer ? t.accentDeep : t.berry, marginTop: SPACING.md, fontWeight: '600' }]}>
                {picked === EMOTION_QUIZ[qIndex].answer ? '答对啦！能叫出情绪的名字，就能接住它。' : '差一点点～再看看这个场景里的身体反应。'}
              </Text>
            )}
          </Card>
        )}
        {gameId === 'emotion' && finished && (
          <ResultCard
            emoji="🎭"
            title={`答对 ${correctCount} / ${EMOTION_QUIZ.length}`}
            body={correctCount >= 5 ? '「情绪词探长」进度已记录！你真的很懂自己的情绪。' : '多玩几次，森林会记住你的进步。'}
            onRetry={() => {
              setQIndex(0);
              setCorrectCount(0);
              setFinished(false);
            }}
          />
        )}

        {/* ── 性格小测 ── */}
        {gameId === 'quiz' && !finished && (
          <Card>
            <Text style={[ts.caption, { color: t.inkTertiary }]}>第 {qIndex + 1} / {PERSONALITY_QUIZ.length} 题</Text>
            <Text style={[ts.title3, { color: t.ink, marginTop: 6, lineHeight: (ts.title3.lineHeight ?? 24) + 2 }]}>{PERSONALITY_QUIZ[qIndex].q}</Text>
            <View style={{ marginTop: SPACING.md, gap: SPACING.sm }}>
              {PERSONALITY_QUIZ[qIndex].options.map((opt, i) => (
                <Pressable
                  key={opt}
                  onPress={() => submitPersonality(i)}
                  style={({ pressed }) => [
                    styles.personOpt,
                    { borderColor: picked === `${i}` ? t.accent : t.line, backgroundColor: picked === `${i}` ? t.surfaceAlt : t.surface },
                    pressed && { opacity: 0.85 },
                  ]}
                >
                  <Text style={[ts.body, { color: t.ink }]}>{opt}</Text>
                </Pressable>
              ))}
            </View>
          </Card>
        )}
        {gameId === 'quiz' && finished && (
          <ResultCard
            emoji="🪞"
            title={`你是「${{ gentle: '温柔型', lively: '活泼型', steady: '沉稳型', curious: '好奇型' }[QUIZ_RESULT_MAP[qIndex % 4]]}」`}
            body="无论哪一型，都是布兰博森林里独一无二的存在。小棘的性格也会随你们的相处慢慢成长。"
            onRetry={() => {
              setQIndex(0);
              setFinished(false);
            }}
          />
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

function ResultCard({ emoji, title, body, onRetry }: { emoji: string; title: string; body: string; onRetry: () => void }) {
  const t = useThemeTokens();
  const ts = useTextSet();
  return (
    <Card style={{ alignItems: 'center', paddingVertical: SPACING.xxl }}>
      <Text style={{ fontSize: 44 }}>{emoji}</Text>
      <Text style={[ts.title3, { color: t.ink, marginTop: SPACING.sm, textAlign: 'center' }]}>{title}</Text>
      <Text style={[ts.footnote, { color: t.inkSoft, textAlign: 'center', marginTop: SPACING.sm, lineHeight: (ts.footnote.lineHeight ?? 16) + 4, paddingHorizontal: SPACING.md }]}>{body}</Text>
      <Chip label="再玩一次" selected onPress={onRetry} />
    </Card>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  pad: { paddingHorizontal: SPACING.lg, paddingTop: 4 },
  body: { padding: SPACING.lg, paddingTop: SPACING.xs },
  centerCol: { alignItems: 'center', paddingTop: SPACING.lg },
  circleWrap: { height: 240, alignItems: 'center', justifyContent: 'center' },
  circleOuter: { width: 150, height: 150, borderRadius: 75, borderWidth: 3, alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(127,160,92,0.12)' },
  circleEmoji: { fontSize: 52 },
  optGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.sm },
  optCell: { width: '31.2%', borderRadius: RADIUS.control, paddingVertical: 12, alignItems: 'center', borderWidth: 1.5, borderColor: 'transparent', gap: 3 },
  optEmoji: { fontSize: 24 },
  mark: { position: 'absolute', top: 4, right: 6, fontSize: 13, fontWeight: '800' },
  personOpt: { borderRadius: RADIUS.control, borderWidth: 1.5, minHeight: 50, paddingVertical: SPACING.sm, paddingHorizontal: SPACING.md, justifyContent: 'center' },
});
