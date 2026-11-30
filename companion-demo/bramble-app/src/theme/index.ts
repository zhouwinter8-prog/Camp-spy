import type { TextStyle } from 'react-native';
import type { AppVersion, Appearance, ColorScheme, GlassTokens, MoodKey, MoodMeta, PersonalityKey } from '@/types';

/**
 * 语义化颜色角色（HIG System Colors 思路）：
 * 每个角色同时提供 light/dark 两套值，由 getTheme(version, scheme) 派生。
 */
export interface ThemeTokens {
  version: AppVersion;
  scheme: ColorScheme;
  /** 页面背景 */
  bg: string;
  /** 分组列表底色（比 bg 略深/浅一档） */
  bgGrouped: string;
  /** elevated 内容卡片表面 */
  surface: string;
  /** 卡片内嵌次级容器 */
  surfaceAlt: string;
  /** primary label */
  ink: string;
  /** secondary label */
  inkSoft: string;
  /** tertiary label / placeholder */
  inkTertiary: string;
  /** hairline separator */
  line: string;
  accent: string;
  accentDeep: string;
  /** 强调色上的文字（自动保证对比度） */
  onAccent: string;
  berry: string;
  gold: string;
  tabActive: string;
  heroOverlay: string;
  glass: GlassTokens;
  // ── 兼容旧字段名（逐步淘汰，勿在新代码使用）──
  /** @deprecated 用 surface */
  card: string;
  /** @deprecated 用 surfaceAlt */
  cardAlt: string;
  /** @deprecated 用 bg */
  bgSoft: string;
}

const teenLight: Omit<ThemeTokens, 'version' | 'scheme' | 'card' | 'cardAlt' | 'bgSoft'> = {
  bg: '#F6F1E3',
  bgGrouped: '#EFE9D8',
  surface: '#FFFDF6',
  surfaceAlt: '#F2EBDA',
  ink: '#3E4A38',
  inkSoft: '#6B7561',
  inkTertiary: '#9AA38E',
  line: '#E2D9C2',
  accent: '#7FA05C',
  accentDeep: '#5C7A40',
  onAccent: '#FFFFFF',
  berry: '#D96A5B',
  gold: '#E3A93C',
  tabActive: '#5C7A40',
  heroOverlay: 'rgba(246,241,227,0.86)',
  glass: {
    blurTint: 'light',
    cardGlass: 'rgba(255,253,246,0.62)',
    cardSolid: '#FFFDF6',
    altGlass: 'rgba(239,231,210,0.55)',
    altSolid: '#F2EBDA',
    stroke: 'rgba(255,255,255,0.75)',
    glow: ['rgba(127,160,92,0.16)', 'rgba(227,169,60,0.13)', 'rgba(110,159,181,0.10)', 'rgba(217,106,91,0.08)'],
  },
};

const teenDark: Omit<ThemeTokens, 'version' | 'scheme' | 'card' | 'cardAlt' | 'bgSoft'> = {
  bg: '#17190F',
  bgGrouped: '#12140C',
  surface: '#23261A',
  surfaceAlt: '#2C3022',
  ink: '#EDEAD9',
  inkSoft: '#B4B6A2',
  inkTertiary: '#84876F',
  line: '#383C2B',
  accent: '#9DBE77',
  accentDeep: '#7FA05C',
  onAccent: '#141A0C',
  berry: '#E58576',
  gold: '#E8BC63',
  tabActive: '#9DBE77',
  heroOverlay: 'rgba(23,25,15,0.82)',
  glass: {
    blurTint: 'dark',
    cardGlass: 'rgba(35,38,26,0.66)',
    cardSolid: '#23261A',
    altGlass: 'rgba(44,48,34,0.55)',
    altSolid: '#2C3022',
    stroke: 'rgba(255,255,255,0.14)',
    glow: ['rgba(127,160,92,0.14)', 'rgba(227,169,60,0.10)', 'rgba(110,159,181,0.10)', 'rgba(217,106,91,0.07)'],
  },
};

const adultLight: Omit<ThemeTokens, 'version' | 'scheme' | 'card' | 'cardAlt' | 'bgSoft'> = {
  bg: '#EFE7E1',
  bgGrouped: '#E7DDD5',
  surface: '#FBF6F1',
  surfaceAlt: '#EFE3DA',
  ink: '#41343F',
  inkSoft: '#6E5F6B',
  inkTertiary: '#9C8C98',
  line: '#DCCEC6',
  accent: '#8A6E8F',
  accentDeep: '#6B5172',
  onAccent: '#FFFFFF',
  berry: '#C4564F',
  gold: '#D29A45',
  tabActive: '#6B5172',
  heroOverlay: 'rgba(239,231,225,0.86)',
  glass: {
    blurTint: 'light',
    cardGlass: 'rgba(251,246,241,0.60)',
    cardSolid: '#FBF6F1',
    altGlass: 'rgba(239,227,218,0.52)',
    altSolid: '#EFE3DA',
    stroke: 'rgba(255,255,255,0.68)',
    glow: ['rgba(138,110,143,0.15)', 'rgba(210,154,69,0.12)', 'rgba(196,86,79,0.08)', 'rgba(110,159,181,0.10)'],
  },
};

const adultDark: Omit<ThemeTokens, 'version' | 'scheme' | 'card' | 'cardAlt' | 'bgSoft'> = {
  bg: '#161215',
  bgGrouped: '#100D10',
  surface: '#211B20',
  surfaceAlt: '#2B2329',
  ink: '#ECE5E9',
  inkSoft: '#B7AAB2',
  inkTertiary: '#867A82',
  line: '#382F36',
  accent: '#AE93B3',
  accentDeep: '#8A6E8F',
  onAccent: '#170F18',
  berry: '#DE7C74',
  gold: '#E0B36A',
  tabActive: '#AE93B3',
  heroOverlay: 'rgba(22,18,21,0.82)',
  glass: {
    blurTint: 'dark',
    cardGlass: 'rgba(33,27,32,0.66)',
    cardSolid: '#211B20',
    altGlass: 'rgba(43,35,41,0.55)',
    altSolid: '#2B2329',
    stroke: 'rgba(255,255,255,0.13)',
    glow: ['rgba(138,110,143,0.14)', 'rgba(210,154,69,0.09)', 'rgba(196,86,79,0.08)', 'rgba(110,159,181,0.09)'],
  },
};

function withLegacy(base: Omit<ThemeTokens, 'version' | 'scheme' | 'card' | 'cardAlt' | 'bgSoft'>, version: AppVersion, scheme: ColorScheme): ThemeTokens {
  return { ...base, version, scheme, card: base.surface, cardAlt: base.surfaceAlt, bgSoft: base.bgGrouped };
}

export const teenTheme = withLegacy(teenLight, 'teen', 'light');
export const adultTheme = withLegacy(adultLight, 'adult', 'light');

export function getTheme(version: AppVersion, scheme: ColorScheme = 'light'): ThemeTokens {
  if (version === 'teen') return withLegacy(scheme === 'dark' ? teenDark : teenLight, version, scheme);
  return withLegacy(scheme === 'dark' ? adultDark : adultLight, version, scheme);
}

// ── Dynamic Type 文字阶梯（iOS Text Styles）──────────────────────────
// default：系统「大字体」关闭时的尺寸；ax：开启 Larger Accessibility Sizes 后的尺寸。
// 每档 lineHeight 随档位收敛补偿（leading compensation），避免大字号行距失控。
export type TextTier =
  | 'largeTitle' | 'title1' | 'title2' | 'title3' | 'headline'
  | 'body' | 'callout' | 'subheadline' | 'footnote' | 'caption' | 'caption2';

type TierSpec = { fs: number; axFs: number; lh: number; axLh: number; fw: TextStyle['fontWeight'] };

const TIERS: Record<TextTier, TierSpec> = {
  largeTitle: { fs: 34, axFs: 41, lh: 41, axLh: 50, fw: '700' },
  title1: { fs: 28, axFs: 33, lh: 34, axLh: 40, fw: '700' },
  title2: { fs: 22, axFs: 26, lh: 28, axLh: 32, fw: '700' },
  title3: { fs: 20, axFs: 23, lh: 25, axLh: 29, fw: '600' },
  headline: { fs: 17, axFs: 20, lh: 22, axLh: 25, fw: '600' },
  body: { fs: 17, axFs: 19, lh: 22, axLh: 24, fw: '400' },
  callout: { fs: 16, axFs: 19, lh: 21, axLh: 24, fw: '400' },
  subheadline: { fs: 15, axFs: 18, lh: 20, axLh: 23, fw: '400' },
  footnote: { fs: 13, axFs: 16, lh: 18, axLh: 21, fw: '400' },
  caption: { fs: 12, axFs: 14, lh: 16, axLh: 18, fw: '400' },
  caption2: { fs: 11, axFs: 13, lh: 13, axLh: 16, fw: '400' },
};

/**
 * 按系统首选字号档位解析文字样式。
 * scaleLevel：0=Default，1..5=加大档，6..11=AX1..AX5（对应 Apple 官方补偿表）。
 */
const SCALE_TO_AX = [false, false, false, true, true, true, true, true, true, true, true, true];
export function resolveText(tier: TextTier, scaleLevel: number): TextStyle {
  const s = TIERS[tier];
  const ax = SCALE_TO_AX[Math.min(Math.max(scaleLevel, 0), 11)];
  return { fontSize: ax ? s.axFs : s.fs, lineHeight: ax ? s.axLh : s.lh, fontWeight: s.fw };
}

export const MOODS: MoodMeta[] = [
  { key: 'happy', label: '开心', emoji: '😄', color: '#E3A93C' },
  { key: 'calm', label: '平静', emoji: '🌿', color: '#7FA05C' },
  { key: 'curious', label: '好奇', emoji: '✨', color: '#6E9FB5' },
  { key: 'tired', label: '疲惫', emoji: '😪', color: '#9A8FB8' },
  { key: 'sad', label: '低落', emoji: '🌧️', color: '#7C93A8' },
  { key: 'angry', label: '烦躁', emoji: '🌋', color: '#D96A5B' },
];

export function moodOf(key: MoodKey): MoodMeta {
  return MOODS.find((m) => m.key === key) ?? MOODS[0];
}

export const PERSONALITIES: { key: PersonalityKey; name: string; desc: string; emoji: string }[] = [
  { key: 'gentle', name: '温柔', desc: '轻声细语，先接住情绪', emoji: '🌙' },
  { key: 'lively', name: '活泼', desc: '元气满满，爱讲冷笑话', emoji: '☀️' },
  { key: 'steady', name: '沉稳', desc: '话不多，句句靠谱', emoji: '🪨' },
  { key: 'curious', name: '好奇', desc: '对世界充满问号', emoji: '🔍' },
];

// 远程 CDN 素材（含 auth_key，必须完整使用）
const CDN = 'https://g.cdn.meoo.host/rsjfg1x3014p/ai-images';
export const IMAGES = {
  cabin: `${CDN}/%E5%B0%8F%E6%9C%A8%E5%B1%8B.png?auth_key=6ac95acd49e580fc8e18e843576c5b194471560cf97155582fca371805290ecc`,
  map: `${CDN}/%E9%97%AF%E5%85%B3%E5%9C%B0%E5%9B%BE.png?auth_key=4b747caa4c66ddfb9527f2c4af1ad49ce9c6c064518d55c052117cb1009aa424`,
  badges: `${CDN}/%E5%BE%BD%E7%AB%A0%E7%BB%84.png?auth_key=ef4180e25c89e1cbfc4cc70cabe25e32ee59f183f936698cb3da5097d591480a`,
  friends: `${CDN}/%E4%BC%99%E4%BC%B4%E6%8F%92%E7%94%BB.png?auth_key=7779b5408a47192b935a987ffa25d4bfd5086bcd1b5e69839c3bedcec37f420a`,
  breathe: `${CDN}/%E5%91%BC%E5%90%B8%E8%83%8C%E6%99%AF.png?auth_key=c410dd6f64f1776c56e1e6462f3b67ba32ea71860f7f921337c65e1ea9c477d3`,
  wardrobe: `${CDN}/%E6%8D%A2%E8%A3%85%E9%97%B4.png?auth_key=708114117613d7180d072467fe494b1c178e2211b40d42ddc1e69def5bd9dc31`,
};

// 日记示例图库（emoji 画布代替真实上传）
export const DIARY_STICKERS = ['🌸', '🍄', '🌈', '🔥', '⭐', '🍂', '🫐', '🌙'];

export const SPACING = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 28 };
export const RADIUS = { field: 10, control: 14, card: 20, sheet: 26, pill: 999 };
