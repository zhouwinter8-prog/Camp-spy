import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { useColorScheme } from 'react-native';
import type {
  AppVersion,
  Appearance,
  BadgeState,
  ChatMessage,
  ColorScheme,
  DiaryEntry,
  MemoryItem,
  MoodKey,
  OutfitSlot,
  PersonalityKey,
  ProfileState,
  QuizResultRecord,
  TodoItem,
  VoiceNote,
} from '@/types';
import { storage } from '@/utils/storage';
import { BADGES, SEED_MEMORIES } from '@/data/static';
import { getTheme } from '@/theme';
import type { ThemeTokens } from '@/theme';

// ── 存储键与归一化边界 ────────────────────────────────────────────
const K = {
  onboarded: 'bb_onboarded_v1',
  version: 'bb_version_v1',
  profile: 'bb_profile_v1',
  diaries: 'bb_diaries_v1',
  voices: 'bb_voices_v1',
  memories: 'bb_memories_v1',
  badges: 'bb_badges_v1',
  outfits: 'bb_outfits_v1',
  worn: 'bb_worn_v1',
  todos: 'bb_todos_v1',
  chats: 'bb_chats_v1',
  personality: 'bb_personality_v1',
  replyLen: 'bb_replylen_v1',
  motion: 'bb_motion_v1',
  streak: 'bb_streak_v1',
  todayMood: 'bb_todaymood_v1',
  stats: 'bb_stats_v1',
  quizResults: 'bb_quizresults_v1',
  appearance: 'bb_appearance_v1',
  extraTypeSteps: 'bb_typesteps_v1',
  reduceTransparency: 'bb_reducetransparency_v1',
};

function str(v: unknown, fallback = ''): string {
  return typeof v === 'string' && v.length > 0 ? v : fallback;
}
function num(v: unknown, fallback = 0): number {
  return typeof v === 'number' && Number.isFinite(v) ? v : fallback;
}
function bool(v: unknown, fallback = false): boolean {
  return typeof v === 'boolean' ? v : fallback;
}

function normalizeDiary(raw: unknown): DiaryEntry | null {
  if (!raw || typeof raw !== 'object') return null;
  const v = raw as Record<string, unknown>;
  const id = str(v.id);
  if (!id) return null;
  const mood = str(v.mood, 'calm') as MoodKey;
  return {
    id,
    date: str(v.date),
    mood,
    content: str(v.content),
    imageIndex: typeof v.imageIndex === 'number' ? v.imageIndex : undefined,
    createdAt: num(v.createdAt),
  };
}

function normalizeTodo(raw: unknown): TodoItem | null {
  if (!raw || typeof raw !== 'object') return null;
  const v = raw as Record<string, unknown>;
  const id = str(v.id);
  if (!id) return null;
  return { id, title: str(v.title), timeText: str(v.timeText) || undefined, done: bool(v.done), createdAt: num(v.createdAt) };
}

function normalizeChat(raw: unknown): ChatMessage | null {
  if (!raw || typeof raw !== 'object') return null;
  const v = raw as Record<string, unknown>;
  const id = str(v.id);
  if (!id) return null;
  const kind = str(v.kind, 'text') as ChatMessage['kind'];
  return {
    id,
    role: str(v.role, 'user') as ChatMessage['role'],
    kind: ['text', 'todo', 'summary', 'care'].includes(kind) ? kind : 'text',
    text: str(v.text),
    expression: str(v.expression) || undefined,
    memorySources: Array.isArray(v.memorySources) ? v.memorySources.filter((source): source is NonNullable<ChatMessage['memorySources']>[number] => !!source && typeof source === 'object' && typeof (source as { id?: unknown }).id === 'string' && typeof (source as { quote?: unknown }).quote === 'string') : undefined,
    pending: bool(v.pending),
    createdAt: num(v.createdAt),
  };
}

function normalizeMemory(raw: unknown): MemoryItem | null {
  if (!raw || typeof raw !== 'object') return null;
  const v = raw as Record<string, unknown>;
  const id = str(v.id);
  if (!id) return null;
  const kind = str(v.kind, 'like') as MemoryItem['kind'];
  return { id, text: str(v.text), kind: ['birthday', 'promise', 'emotion', 'like'].includes(kind) ? kind : 'like' };
}

function normalizeQuizResult(raw: unknown): QuizResultRecord | null {
  if (!raw || typeof raw !== 'object') return null;
  const v = raw as Record<string, unknown>;
  const quizId = str(v.quizId);
  if (!quizId) return null;
  const dims = Array.isArray(v.dims)
    ? v.dims
        .filter((d): d is Record<string, unknown> => !!d && typeof d === 'object')
        .map((d) => ({ id: str(d.id), pct: Math.min(1, Math.max(0, num(d.pct))), label: str(d.label) }))
        .filter((d) => !!d.id)
    : [];
  return {
    quizId,
    resultKey: typeof v.resultKey === 'string' ? v.resultKey : null,
    resultLabel: str(v.resultLabel),
    resultEmoji: str(v.resultEmoji),
    comboTitle: str(v.comboTitle),
    dims,
    completedAt: num(v.completedAt),
  };
}

export function todayStr(): string {
  const d = new Date();
  return `${d.getFullYear()}-${`${d.getMonth() + 1}`.padStart(2, '0')}-${`${d.getDate()}`.padStart(2, '0')}`;
}

export function monthPrefix(date: string): string {
  return date.slice(0, 7);
}

export interface StatsShape {
  cheersSent: number;
  emotionCorrect: number;
  breathDone: number;
  quizDone: number;
  coopDone: number;
  squadCreated: boolean;
  outfitWornOnce: boolean;
}

const DEFAULT_STATS: StatsShape = {
  cheersSent: 0,
  emotionCorrect: 0,
  breathDone: 0,
  quizDone: 0,
  coopDone: 0,
  squadCreated: false,
  outfitWornOnce: false,
};

interface StreakShape {
  lastDate: string;
  days: number;
}

export interface UnlockEvent {
  id: string;
  title: string;
  desc: string;
}

interface AppStateValue {
  ready: boolean;
  onboarded: boolean;
  appVersion: AppVersion;
  profile: ProfileState;
  diaries: DiaryEntry[];
  voices: VoiceNote[];
  memories: MemoryItem[];
  badges: Record<string, BadgeState>;
  ownedOutfits: string[];
  worn: Partial<Record<OutfitSlot, string>>;
  todos: TodoItem[];
  chats: ChatMessage[];
  personality: PersonalityKey;
  replyLen: 'short' | 'mid' | 'long';
  motionOn: boolean;
  /** 外观偏好：跟随系统/强制浅色/强制深色 */
  appearance: Appearance;
  /** 用户在设置里额外加大的字号档数（0..3） */
  extraTypeSteps: number;
  /** 降低透明度（对齐 iOS 辅助功能）：玻璃材质改为实心表面 */
  reduceTransparency: boolean;
  /** 解析后的实际色彩方案（appearance=system 时取系统值） */
  colorScheme: ColorScheme;
  streak: StreakShape;
  todayMood: MoodKey | null;
  stats: StatsShape;
  /** 心灵测评馆：quizId → 最近一次结果 */
  quizResults: Record<string, QuizResultRecord>;
  unlockQueue: UnlockEvent[];
  dismissUnlock: (id: string) => void;

  completeOnboarding: (version: AppVersion) => void;
  setAppVersion: (v: AppVersion) => void;
  setProfile: (p: ProfileState) => void;
  addDiary: (d: Omit<DiaryEntry, 'id' | 'createdAt'>) => void;
  updateDiary: (id: string, patch: Partial<Pick<DiaryEntry, 'content' | 'mood' | 'imageIndex'>>) => void;
  removeDiary: (id: string) => void;
  addVoice: (voice: { durationSec: number; uri?: string; transcript?: string }) => void;
  removeVoice: (id: string) => void;
  forgetMemory: (id: string) => void;
  wearOutfit: (slot: OutfitSlot, id: string) => void;
  addTodo: (t: Omit<TodoItem, 'id' | 'createdAt' | 'done'>) => void;
  toggleTodo: (id: string) => void;
  removeTodo: (id: string) => void;
  pushChat: (m: Omit<ChatMessage, 'id' | 'createdAt'>) => string;
  replaceChats: (messages: ChatMessage[]) => void;
  updateChat: (id: string, patch: Partial<ChatMessage>) => void;
  clearChats: () => void;
  setPersonality: (p: PersonalityKey) => void;
  setReplyLen: (r: 'short' | 'mid' | 'long') => void;
  setMotionOn: (on: boolean) => void;
  setAppearance: (a: Appearance) => void;
  setExtraTypeSteps: (n: number) => void;
  setReduceTransparency: (on: boolean) => void;
  bumpStat: (patch: Partial<StatsShape>) => void;
  markTodayMood: (m: MoodKey) => void;
  /** 保存一套问卷的结果，同时计入 quizDone（联动「认识自己」徽章与橡果小帽） */
  saveQuizResult: (r: QuizResultRecord) => void;
  resetAll: () => void;
}

const AppStateContext = createContext<AppStateValue | null>(null);

export function useAppState(): AppStateValue {
  const ctx = useContext(AppStateContext);
  if (!ctx) throw new Error('useAppState 必须在 AppStateProvider 内使用');
  return ctx;
}

function uid(prefix: string): string {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
}

/**
 * 全局状态 Provider。
 * 注意：必须挂在根布局 src/app/_layout.tsx，覆盖全部路由（含 version-select、welcome），
 * 否则 Splash 分流到这些页面时 useAppState 会因缺少 Provider 抛错。
 */
export function AppStateProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const [onboarded, setOnboarded] = useState(false);
  const [appVersion, setAppVersionState] = useState<AppVersion>('teen');
  const [profile, setProfileState] = useState<ProfileState>({ nickname: '小棘的朋友', avatarEmoji: '🦔' });
  const [diaries, setDiaries] = useState<DiaryEntry[]>([]);
  const [voices, setVoices] = useState<VoiceNote[]>([]);
  const [memories, setMemories] = useState<MemoryItem[]>(SEED_MEMORIES);
  const [badges, setBadges] = useState<Record<string, BadgeState>>({});
  const [ownedOutfits, setOwnedOutfits] = useState<string[]>(['o_moss']);
  const [worn, setWorn] = useState<Partial<Record<OutfitSlot, string>>>({});
  const [todos, setTodos] = useState<TodoItem[]>([]);
  const [chats, setChats] = useState<ChatMessage[]>([]);
  const [personality, setPersonality] = useState<PersonalityKey>('gentle');
  const [replyLen, setReplyLen] = useState<'short' | 'mid' | 'long'>('mid');
  const [motionOn, setMotionOn] = useState(true);
  const [appearance, setAppearanceState] = useState<Appearance>('system');
  const [extraTypeSteps, setExtraTypeStepsState] = useState(0);
  const [reduceTransparency, setReduceTransparencyState] = useState(false);
  const systemScheme = useColorScheme();
  const [streak, setStreak] = useState<StreakShape>({ lastDate: '', days: 0 });
  const [todayMood, setTodayMood] = useState<MoodKey | null>(null);
  const [stats, setStats] = useState<StatsShape>(DEFAULT_STATS);
  const [quizResults, setQuizResults] = useState<Record<string, QuizResultRecord>>({});
  const [unlockQueue, setUnlockQueue] = useState<UnlockEvent[]>([]);

  // 启动：从本机存储恢复
  useEffect(() => {
    try {
      setOnboarded(storage.get<boolean>(K.onboarded, false));
      const ver = storage.get<string>(K.version, 'teen');
      setAppVersionState(ver === 'adult' ? 'adult' : 'teen');
      const p = storage.get<Partial<ProfileState>>(K.profile, {});
      setProfileState({ nickname: str(p.nickname, '小棘的朋友'), avatarEmoji: str(p.avatarEmoji, '🦔'), avatarUri: str(p.avatarUri) || undefined });
      const ds = storage.get<unknown[]>(K.diaries, []);
      setDiaries(Array.isArray(ds) ? ds.map(normalizeDiary).filter((x): x is DiaryEntry => !!x) : []);
      const vs = storage.get<unknown[]>(K.voices, []);
      setVoices(
        Array.isArray(vs)
          ? vs
              .filter((r): r is Record<string, unknown> => !!r && typeof r === 'object')
              .map((r) => ({ id: str(r.id), durationSec: num(r.durationSec), date: str(r.date), createdAt: num(r.createdAt), uri: str(r.uri) || undefined, transcript: str(r.transcript) || undefined }))
              .filter((v) => !!v.id)
          : [],
      );
      const ms = storage.get<unknown[]>(K.memories, []);
      setMemories(Array.isArray(ms) && ms.length > 0 ? ms.map(normalizeMemory).filter((x): x is MemoryItem => !!x) : SEED_MEMORIES);
      const bs = storage.get<Record<string, BadgeState>>(K.badges, {});
      setBadges(bs && typeof bs === 'object' ? bs : {});
      const os = storage.get<string[]>(K.outfits, ['o_moss']);
      setOwnedOutfits(Array.isArray(os) && os.length > 0 ? os.filter((x) => typeof x === 'string') : ['o_moss']);
      const wn = storage.get<Partial<Record<OutfitSlot, string>>>(K.worn, {});
      setWorn(wn && typeof wn === 'object' ? wn : {});
      const td = storage.get<unknown[]>(K.todos, []);
      setTodos(Array.isArray(td) ? td.map(normalizeTodo).filter((x): x is TodoItem => !!x) : []);
      const ch = storage.get<unknown[]>(K.chats, []);
      setChats(Array.isArray(ch) ? ch.map(normalizeChat).filter((x): x is ChatMessage => !!x) : []);
      const per = storage.get<string>(K.personality, 'gentle');
      setPersonality(['gentle', 'lively', 'steady', 'curious'].includes(per) ? (per as PersonalityKey) : 'gentle');
      const rl = storage.get<string>(K.replyLen, 'mid');
      setReplyLen(rl === 'short' || rl === 'long' ? rl : 'mid');
      setMotionOn(storage.get<boolean>(K.motion, true));
      const ap = storage.get<string>(K.appearance, 'system');
      setAppearanceState(ap === 'light' || ap === 'dark' ? (ap as Appearance) : 'system');
      setExtraTypeStepsState(Math.min(3, Math.max(0, num(storage.get<number>(K.extraTypeSteps, 0)))));
      setReduceTransparencyState(bool(storage.get<boolean>(K.reduceTransparency, false), false));
      const sk = storage.get<Partial<StreakShape>>(K.streak, {});
      setStreak({ lastDate: str(sk.lastDate), days: num(sk.days) });
      const tm = storage.get<string | null>(K.todayMood, null);
      setTodayMood(tm && ['happy', 'calm', 'tired', 'sad', 'angry', 'curious'].includes(tm) ? (tm as MoodKey) : null);
      const st = storage.get<Partial<StatsShape>>(K.stats, {});
      setStats({ ...DEFAULT_STATS, ...(st && typeof st === 'object' ? st : {}) });
      const qr = storage.get<Record<string, unknown>>(K.quizResults, {});
      if (qr && typeof qr === 'object') {
        const out: Record<string, QuizResultRecord> = {};
        Object.entries(qr).forEach(([k, v]) => {
          const r = normalizeQuizResult(v);
          if (r) out[k] = r;
        });
        setQuizResults(out);
      }
    } catch (e) {
      console.warn('[AppState] 本地数据恢复失败，使用默认值', e);
    } finally {
      setReady(true);
    }
  }, []);

  // 持久化
  const persist = useCallback(<T,>(key: string, value: T) => {
    try {
      storage.set(key, value);
    } catch (e) {
      console.warn(`[AppState] 写入 ${key} 失败`, e);
    }
  }, []);

  useEffect(() => { if (ready) persist(K.onboarded, onboarded); }, [ready, onboarded, persist]);
  useEffect(() => { if (ready) persist(K.version, appVersion); }, [ready, appVersion, persist]);
  useEffect(() => { if (ready) persist(K.profile, profile); }, [ready, profile, persist]);
  useEffect(() => { if (ready) persist(K.diaries, diaries); }, [ready, diaries, persist]);
  useEffect(() => { if (ready) persist(K.voices, voices); }, [ready, voices, persist]);
  useEffect(() => { if (ready) persist(K.memories, memories); }, [ready, memories, persist]);
  useEffect(() => { if (ready) persist(K.badges, badges); }, [ready, badges, persist]);
  useEffect(() => { if (ready) persist(K.outfits, ownedOutfits); }, [ready, ownedOutfits, persist]);
  useEffect(() => { if (ready) persist(K.worn, worn); }, [ready, worn, persist]);
  useEffect(() => { if (ready) persist(K.todos, todos); }, [ready, todos, persist]);
  useEffect(() => { if (ready) persist(K.chats, chats); }, [ready, chats, persist]);
  useEffect(() => { if (ready) persist(K.personality, personality); }, [ready, personality, persist]);
  useEffect(() => { if (ready) persist(K.replyLen, replyLen); }, [ready, replyLen, persist]);
  useEffect(() => { if (ready) persist(K.motion, motionOn); }, [ready, motionOn, persist]);
  useEffect(() => { if (ready) persist(K.appearance, appearance); }, [ready, appearance, persist]);
  useEffect(() => { if (ready) persist(K.extraTypeSteps, extraTypeSteps); }, [ready, extraTypeSteps, persist]);
  useEffect(() => { if (ready) persist(K.reduceTransparency, reduceTransparency); }, [ready, reduceTransparency, persist]);
  useEffect(() => { if (ready) persist(K.streak, streak); }, [ready, streak, persist]);
  useEffect(() => { if (ready) persist(K.todayMood, todayMood); }, [ready, todayMood, persist]);
  useEffect(() => { if (ready) persist(K.stats, stats); }, [ready, stats, persist]);
  useEffect(() => { if (ready) persist(K.quizResults, quizResults); }, [ready, quizResults, persist]);

  const earnedBadgeIds = useMemo(() => Object.keys(badges).filter((k) => badges[k]?.earnedAt), [badges]);

  // 徽章条件求值（派生计算，不引入额外 effect 循环）
  useEffect(() => {
    if (!ready) return;
    const monthCount = diaries.filter((d) => monthPrefix(d.date) === todayStr().slice(0, 7)).length;
    const doneTodos = todos.filter((t) => t.done).length;
    const conditions: Record<string, boolean> = {
      b_first_diary: diaries.length >= 1,
      b_unlock10: monthCount >= 10,
      b_whisper: voices.length >= 1,
      b_breathe: stats.breathDone >= 1,
      b_quiz: stats.quizDone >= 1,
      b_emotion5: stats.emotionCorrect >= 5,
      b_star3: stats.coopDone >= 1,
      b_coop1: stats.coopDone >= 1,
      b_cheer5: stats.cheersSent >= 5,
      b_squad: stats.squadCreated,
      b_todo3: doneTodos >= 3,
      b_outfit: stats.outfitWornOnce,
      b_day3: streak.days >= 3,
      b_streak7: streak.days >= 7,
    };
    const newlyEarned = BADGES.filter((b) => conditions[b.id] && !badges[b.id]?.earnedAt);
    if (newlyEarned.length > 0) {
      const now = Date.now();
      setBadges((prev) => {
        const next = { ...prev };
        newlyEarned.forEach((b) => {
          next[b.id] = { earnedAt: now };
        });
        return next;
      });
      setUnlockQueue((prev) => [
        ...prev,
        ...newlyEarned.map((b) => ({ id: `u_${b.id}_${now}`, title: `获得徽章「${b.name}」`, desc: b.story })),
      ]);
    }
  }, [ready, diaries, voices, stats, todos, streak, badges, earnedBadgeIds]);

  // 月度日记解锁配饰
  useEffect(() => {
    if (!ready) return;
    const monthCount = diaries.filter((d) => monthPrefix(d.date) === todayStr().slice(0, 7)).length;
    if (monthCount >= 10 && !ownedOutfits.includes('o_berry')) {
      setOwnedOutfits((prev) => (prev.includes('o_berry') ? prev : [...prev, 'o_berry']));
      setUnlockQueue((prev) => [
        ...prev,
        { id: `u_unlock_berry_${Date.now()}`, title: '本月写满 10 篇日记！', desc: '新配饰「浆果红外套」已放入你的衣橱。' },
      ]);
    }
  }, [ready, diaries, ownedOutfits]);

  const touchStreak = useCallback(() => {
    const t = todayStr();
    setStreak((prev) => {
      if (prev.lastDate === t) return prev;
      const y = new Date();
      y.setDate(y.getDate() - 1);
      const yesterday = `${y.getFullYear()}-${`${y.getMonth() + 1}`.padStart(2, '0')}-${`${y.getDate()}`.padStart(2, '0')}`;
      return { lastDate: t, days: prev.lastDate === yesterday ? prev.days + 1 : 1 };
    });
  }, []);

  const value: AppStateValue = useMemo(
    () => ({
      ready,
      onboarded,
      appVersion,
      profile,
      diaries,
      voices,
      memories,
      badges,
      ownedOutfits,
      worn,
      todos,
      chats,
      personality,
      replyLen,
      motionOn,
      appearance,
      extraTypeSteps,
      reduceTransparency,
      colorScheme: (appearance === 'system' ? systemScheme : appearance) as ColorScheme,
      streak,
      todayMood,
      stats,
      quizResults,
      unlockQueue,
      dismissUnlock: (id) => setUnlockQueue((prev) => prev.filter((u) => u.id !== id)),
      completeOnboarding: (v) => {
        setAppVersionState(v);
        setOnboarded(true);
      },
      setAppVersion: (v) => setAppVersionState(v),
      setProfile: (p) => setProfileState(p),
      addDiary: (d) => {
        setDiaries((prev) => [{ ...d, id: uid('d'), createdAt: Date.now() }, ...prev]);
        touchStreak();
      },
      updateDiary: (id, patch) => setDiaries((prev) => prev.map((x) => (x.id === id ? { ...x, ...patch } : x))),
      removeDiary: (id) => setDiaries((prev) => prev.filter((x) => x.id !== id)),
      addVoice: (voice) => {
        setVoices((prev) => [
          { id: uid('v'), ...voice, date: todayStr(), createdAt: Date.now() },
          ...prev,
        ]);
        touchStreak();
      },
      removeVoice: (id) => setVoices((prev) => prev.filter((x) => x.id !== id)),
      forgetMemory: (id) => setMemories((prev) => prev.filter((x) => x.id !== id)),
      wearOutfit: (slot, id) => {
        setWorn((prev) => ({ ...prev, [slot]: id }));
        setStats((prev) => (prev.outfitWornOnce ? prev : { ...prev, outfitWornOnce: true }));
      },
      addTodo: (t) => setTodos((prev) => [{ ...t, id: uid('t'), done: false, createdAt: Date.now() }, ...prev]),
      toggleTodo: (id) => setTodos((prev) => prev.map((x) => (x.id === id ? { ...x, done: !x.done } : x))),
      removeTodo: (id) => setTodos((prev) => prev.filter((x) => x.id !== id)),
      pushChat: (m) => {
        const id = uid('c');
        setChats((prev) => [...prev, { ...m, id, createdAt: Date.now() }]);
        return id;
      },
      replaceChats: (messages) => setChats(messages.map(normalizeChat).filter((item): item is ChatMessage => !!item)),
      updateChat: (id, patch) => setChats((prev) => prev.map((item) => item.id === id ? { ...item, ...patch } : item)),
      clearChats: () => setChats([]),
      setPersonality: (p) => setPersonality(p),
      setReplyLen: (r) => setReplyLen(r),
      setMotionOn: (on) => setMotionOn(on),
      setAppearance: (a) => setAppearanceState(a),
      setExtraTypeSteps: (n) => setExtraTypeStepsState(Math.min(3, Math.max(0, n))),
      setReduceTransparency: (on) => setReduceTransparencyState(on),
      bumpStat: (patch) => setStats((prev) => ({ ...prev, ...patch })),
      markTodayMood: (m) => {
        setTodayMood(m);
        touchStreak();
      },
      saveQuizResult: (r) => {
        setQuizResults((prev) => ({ ...prev, [r.quizId]: r }));
        setStats((prev) => ({ ...prev, quizDone: prev.quizDone + 1 }));
      },
      resetAll: () => {
        Object.values(K).forEach((key) => {
          try {
            storage.remove(key);
          } catch {
            // 清除失败时忽略，下方状态重置仍会生效
          }
        });
        setOnboarded(false);
        setDiaries([]);
        setVoices([]);
        setMemories(SEED_MEMORIES);
        setBadges({});
        setOwnedOutfits(['o_moss']);
        setWorn({});
        setTodos([]);
        setChats([]);
        setStreak({ lastDate: '', days: 0 });
        setTodayMood(null);
        setStats(DEFAULT_STATS);
        setQuizResults({});
        setUnlockQueue([]);
        setReduceTransparencyState(false);
      },
    }),
    [
      ready, onboarded, appVersion, profile, diaries, voices, memories, badges, ownedOutfits, worn,
      todos, chats, personality, replyLen, motionOn, appearance, extraTypeSteps, reduceTransparency, systemScheme, streak, todayMood, stats, quizResults, unlockQueue, touchStreak,
    ],
  );

  return <AppStateContext.Provider value={value}>{children}</AppStateContext.Provider>;
}

/** 便捷 hook：当前主题（version × 外观双维派生） */
export function useTheme(): ThemeTokens {
  const { appVersion, colorScheme } = useAppState();
  return getTheme(appVersion, colorScheme);
}
