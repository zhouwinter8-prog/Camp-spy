// ── 全局业务类型契约（所有页面/组件共享） ──────────────────────────

export type AppVersion = 'teen' | 'adult';

export type MoodKey = 'happy' | 'calm' | 'tired' | 'sad' | 'angry' | 'curious';

export interface MoodMeta {
  key: MoodKey;
  label: string;
  emoji: string;
  color: string;
}

export interface DiaryEntry {
  id: string;
  date: string; // YYYY-MM-DD
  mood: MoodKey;
  content: string;
  imageIndex?: number; // 示例图库下标
  createdAt: number;
}

export interface VoiceNote {
  id: string;
  durationSec: number;
  date: string;
  createdAt: number;
  uri?: string;
  transcript?: string;
}

export interface MemoryItem {
  id: string;
  text: string;
  kind: 'birthday' | 'promise' | 'emotion' | 'like';
}

export type OutfitSlot = 'coat' | 'hat' | 'scarf' | 'glasses' | 'bag';

export interface OutfitItem {
  id: string;
  slot: OutfitSlot;
  name: string;
  color: string;
  emoji: string;
  unlockHint: string; // 达成条件文案
}

export interface BadgeDef {
  id: string;
  name: string;
  series: 'explore' | 'record' | 'friend' | 'life';
  desc: string;
  story: string;
  emoji: string;
  color: string;
}

export interface BadgeState {
  earnedAt?: number; // 未获得则无此字段
}

export interface LevelNode {
  id: string;
  chapterId: string;
  title: string;
  type: 'solo' | 'coop';
  desc: string;
}

export interface ChapterDef {
  id: string;
  name: string;
  theme: string;
  color: string;
  needStars: number; // 解锁本章所需累计星数
}

export interface LevelProgress {
  stars: number; // 0-3
}

export interface SquadMember {
  id: string;
  name: string;
  emoji: string;
  progress: number; // 0-100
  cheersReceived: number;
}

export type PersonalityKey = 'gentle' | 'lively' | 'steady' | 'curious';

export type ChatRole = 'user' | 'agent';

export type ChatKind = 'text' | 'todo' | 'summary' | 'care';

export interface ChatMessage {
  id: string;
  role: ChatRole;
  kind: ChatKind;
  text: string;
  todo?: TodoItem;
  expression?: string;
  memorySources?: { id: string; quote: string; recordedAt: string | null; event?: { id: string; title: string; policy: string } }[];
  pending?: boolean;
  createdAt: number;
}

export interface TodoItem {
  id: string;
  title: string;
  timeText?: string;
  done: boolean;
  createdAt: number;
}

export interface MiniGameResult {
  gameId: string;
  ok: boolean;
  scoreText: string;
}

// ── 心灵测评馆：每套问卷只保留最近一次结果 ──
export interface QuizDimRecord {
  id: string;
  /** 归一化得分 0..1 */
  pct: number;
  /** 该维度命中的趣味标签 */
  label: string;
}

export interface QuizResultRecord {
  quizId: string;
  /** quadrant/count 模式的结果键；dimension 模式为 null */
  resultKey: string | null;
  resultLabel: string;
  resultEmoji: string;
  /** dimension 模式的星球组合标题 */
  comboTitle: string;
  dims: QuizDimRecord[];
  completedAt: number;
}

export interface ClassCheckinTask {
  id: string;
  title: string;
  date: string;
  joined: number;
}

export interface ProfileState {
  nickname: string;
  avatarEmoji: string;
  /** 用户从相册或摄像头创建、已复制到 App 文档目录的本机头像 URI */
  avatarUri?: string;
}

// ── 外观偏好与色彩方案 ──
export type Appearance = 'system' | 'light' | 'dark';
export type ColorScheme = 'light' | 'dark';

// ── 液态玻璃视觉 token（iOS UIBlurEffect / Web backdrop-filter，Android 半透明降级） ──
export interface GlassTokens {
  /** BlurView tint 模式 */
  blurTint: 'light' | 'dark';
  /** iOS/Web 卡片玻璃底色（半透明白/奶） */
  cardGlass: string;
  /** Android 降级卡片色（近实色） */
  cardSolid: string;
  /** iOS/Web 强调玻璃底（chip 未选、弹层） */
  altGlass: string;
  /** Android 降级强调色 */
  altSolid: string;
  /** 玻璃高光描边 */
  stroke: string;
  /** 背景色斑渐变（自上而下） */
  glow: [string, string, string, string];
}

// ── 响应式布局度量（宽屏/折叠展开态适配） ──
export interface LayoutMetrics {
  windowWidth: number;
  /** 宽档：平板或窗口 ≥700pt（覆盖未来双屏展开态） */
  isWide: boolean;
  /** 正文限宽容器最大宽度 */
  contentMaxWidth: number;
  /** 网格列数加成（窄屏 0，宽屏 +1） */
  gridExtraCols: number;
}
