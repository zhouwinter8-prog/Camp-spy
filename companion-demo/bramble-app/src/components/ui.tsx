// iOS HIG 风格共享组件库：语义色 token + Dynamic Type 阶梯 + elevated 表面
import React, { useEffect, useRef } from 'react';
import type { ColorValue, StyleProp, TextStyle, ViewStyle } from 'react-native';
import { ActivityIndicator, Animated, Easing, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Svg, { Circle, Path } from 'react-native-svg';
import { LinearGradient } from 'expo-linear-gradient';
import { GlassPressable, LiquidGlass } from '@/components/LiquidGlass';
import { useAppState } from '@/state/AppState';
import { getTheme, RADIUS, SPACING } from '@/theme';
import type { ThemeTokens } from '@/theme';
import { useTypeLevel } from '@/hooks/useAdaptiveText';
import { resolveText } from '@/theme';
import type { TextTier } from '@/theme';

export function useThemeTokens(): ThemeTokens {
  const { appVersion, colorScheme } = useAppState();
  return getTheme(appVersion, colorScheme);
}

/** 当前文字档位（供页面级批量解析） */
export { useTypeLevel };

/** 自适应文字样式 hook：useText('body') → 随系统字号变化的 TextStyle */
export function useText(tier: TextTier): TextStyle {
  const level = useTypeLevel();
  return resolveText(tier, level);
}

/** 整套阶梯一次取齐，页面内 t.ts.headline 直接用 */
export function useTextSet() {
  const level = useTypeLevel();
  const tiers: TextTier[] = ['largeTitle', 'title1', 'title2', 'title3', 'headline', 'body', 'callout', 'subheadline', 'footnote', 'caption', 'caption2'];
  const out = {} as Record<TextTier, TextStyle>;
  tiers.forEach((x) => { out[x] = resolveText(x, level); });
  return out;
}

/**
 * 液态玻璃表面（兼容入口）：仅用于悬浮件（TabBar/弹层）。
 * 内部统一委托 LiquidGlass 材质内核（Skia 真折射 / Web backdrop-filter / 降低透明度实心降级）。
 * overlayColor 作为环境 tint 传入；intensity/strokeColor 保留签名兼容，材质参数由 preset 决定。
 */
export function GlassSurface({
  radius = RADIUS.sheet,
  tint,
  overlayColor,
  style,
  children,
}: {
  radius?: number;
  intensity?: number;
  tint: 'light' | 'dark';
  overlayColor: string;
  strokeColor?: string;
  style?: StyleProp<ViewStyle>;
  children?: React.ReactNode;
}) {
  // overlayColor 可能是 rgba(...)：解析成纯 hex 交给材质内核做环境着色
  const hex = rgbaToHex(overlayColor);
  return (
    <LiquidGlass preset="regular" radius={radius} tint={hex ?? undefined} style={style}>
      {children}
    </LiquidGlass>
  );
}

/** rgba(r,g,b,a)/rgb()/hex → #RRGGBB；解析失败返回 null（材质取主题默认色） */
function rgbaToHex(color: string): string | null {
  if (color.startsWith('#')) return color.slice(0, 7);
  const m = color.match(/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/);
  if (!m) return null;
  const to2 = (n: string) => Math.min(255, Math.max(0, parseInt(n, 10))).toString(16).padStart(2, '0');
  return `#${to2(m[1])}${to2(m[2])}${to2(m[3])}`;
}

/** 页面背景环境光：极淡色斑，仅为悬浮玻璃提供折射内容 */
export function GlowBackdrop() {
  const t = useThemeTokens();
  const g = t.glass.glow;
  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill as object}>
      <LinearGradient
        colors={[g[0], 'rgba(0,0,0,0)', g[1]]}
        locations={[0, 0.5, 1]}
        start={{ x: 0, y: 0 }}
        end={{ x: 1, y: 1 }}
        style={StyleSheet.absoluteFill as object}
      />
      <LinearGradient
        colors={['rgba(0,0,0,0)', g[2], 'rgba(0,0,0,0)']}
        locations={[0.2, 0.62, 1]}
        start={{ x: 0.1, y: 0.4 }}
        end={{ x: 0.7, y: 1 }}
        style={StyleSheet.absoluteFill as object}
      />
    </View>
  );
}

/** 呼吸圆；关闭动效时静态 */
export function BreathingDot({ size = 14, color }: { size?: number; color?: string }) {
  const t = useThemeTokens();
  const { motionOn } = useAppState();
  const scale = useRef(new Animated.Value(1)).current;
  useEffect(() => {
    if (!motionOn) {
      scale.setValue(1);
      return;
    }
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(scale, { toValue: 1.25, duration: 3000, easing: Easing.inOut(Easing.sin), useNativeDriver: true }),
        Animated.timing(scale, { toValue: 1, duration: 4000, easing: Easing.inOut(Easing.sin), useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [motionOn, scale]);
  return (
    <Animated.View
      style={[{ width: size, height: size, borderRadius: size / 2, backgroundColor: color ?? t.accent, transform: [{ scale }] }]}
    />
  );
}

/** iOS grouped-list 的 elevated 卡片表面（实心，非玻璃） */
export function Card({
  children,
  style,
  onPress,
}: {
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
  onPress?: () => void;
}) {
  const t = useThemeTokens();
  const Cmp = onPress ? Pressable : View;
  return (
    <Cmp
      onPress={onPress}
      hitSlop={onPress ? undefined : 0}
      style={({ pressed }) => [
        styles.cardBase,
        { backgroundColor: t.surface },
        pressed ? { opacity: 0.8 } : null,
        style,
      ]}
    >
      {children}
    </Cmp>
  );
}

/** grouped section header：tertiary 小字 */
export function SectionTitle({ title, right }: { title: string; right?: React.ReactNode }) {
  const t = useThemeTokens();
  const ts = useTextSet();
  return (
    <View style={styles.sectionRow}>
      <Text style={[ts.footnote, { color: t.inkTertiary, textTransform: 'uppercase', letterSpacing: 0.4, flexShrink: 1 }]} numberOfLines={1}>
        {title}
      </Text>
      {right}
    </View>
  );
}

/** iOS filter chip */
export function Chip({
  label,
  selected,
  onPress,
  color,
}: {
  label: string;
  selected?: boolean;
  onPress?: () => void;
  color?: string;
}) {
  const t = useThemeTokens();
  const ts = useTextSet();
  const c = color ?? t.accent;
  return (
    <Pressable onPress={onPress} hitSlop={6}>
      <View
        style={[
          styles.chip,
          selected
            ? { backgroundColor: c, borderColor: c }
            : { backgroundColor: t.surfaceAlt, borderColor: 'transparent' },
        ]}
      >
        <Text style={[ts.callout, { fontWeight: '500', color: selected ? t.onAccent : t.ink }]}>{label}</Text>
      </View>
    </Pressable>
  );
}

/** 快捷词/筛选器横滑行 */
export function FilterRow({ children, style }: { children: React.ReactNode; style?: StyleProp<ViewStyle> }) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={[styles.filterRow, style]}>
      {children}
    </ScrollView>
  );
}

/** iOS filled/bordered/plain 按钮；glass/glassProminent 对齐官方 Liquid Glass 按钮样式 */
export function PrimaryButton({
  label,
  onPress,
  disabled,
  style,
  color,
  variant = 'filled',
  loading,
}: {
  label: string;
  onPress: () => void;
  disabled?: boolean;
  style?: StyleProp<ViewStyle>;
  color?: ColorValue;
  variant?: 'filled' | 'bordered' | 'plain' | 'glass' | 'glassProminent';
  loading?: boolean;
}) {
  const t = useThemeTokens();
  const ts = useTextSet();
  const base = [styles.btn, style];
  if (variant === 'glass' || variant === 'glassProminent') {
    // glass：通透材质 + 强调色文字；glassProminent：着色材质 + 反白文字（官方 prominentGlass）
    const prominent = variant === 'glassProminent';
    const tintHex = typeof color === 'string' && color.startsWith('#') ? color : t.accent;
    return (
      <GlassPressable
        onPress={onPress}
        preset={prominent ? 'regular' : 'clear'}
        radius={RADIUS.control}
        tint={tintHex}
        disabled={disabled || loading}
        style={base}
      >
        {loading ? (
          <ActivityIndicator color={prominent ? t.onAccent : t.accentDeep} />
        ) : (
          <Text style={[ts.headline, { color: prominent ? t.onAccent : t.accentDeep }]} numberOfLines={1}>{label}</Text>
        )}
      </GlassPressable>
    );
  }
  if (variant === 'plain') {
    return (
      <Pressable onPress={onPress} disabled={disabled || loading} style={({ pressed }) => [base, { paddingVertical: 8 }, pressed && { opacity: 0.6 }, (disabled || loading) && { opacity: 0.4 }]}>
        <Text style={[ts.headline, { color: disabled ? t.inkTertiary : (color as string) ?? t.accentDeep, textAlign: 'center' }]}>{label}</Text>
      </Pressable>
    );
  }
  const filled = variant === 'filled';
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled || loading}
      style={({ pressed }) => [
        base,
        filled
          ? { backgroundColor: disabled ? t.line : (color as string) ?? t.accentDeep }
          : { backgroundColor: t.surfaceAlt, borderWidth: StyleSheet.hairlineWidth, borderColor: t.line },
        pressed ? { opacity: 0.75 } : null,
        (disabled || loading) && { opacity: 0.5 },
      ]}
    >
      {loading ? (
        <ActivityIndicator color={filled ? t.onAccent : t.accentDeep} />
      ) : (
        <Text style={[ts.headline, { color: filled ? t.onAccent : t.accentDeep }]} numberOfLines={1}>{label}</Text>
      )}
    </Pressable>
  );
}

/** grouped list cell：左图标槽 + 标题/副标题 + 右 accessory */
export function ListCell({
  icon,
  iconColor,
  title,
  subtitle,
  accessory,
  onPress,
  showSeparator = true,
  selected,
}: {
  icon?: React.ReactNode;
  iconColor?: string;
  title: string;
  subtitle?: string;
  accessory?: 'disclosure' | 'checkmark' | 'switch-none' | React.ReactNode;
  onPress?: () => void;
  showSeparator?: boolean;
  selected?: boolean;
}) {
  const t = useThemeTokens();
  const ts = useTextSet();
  const inner = (
    <View style={styles.cellRow}>
      {icon !== undefined && (
        <View style={[styles.cellIcon, iconColor ? { backgroundColor: iconColor } : null]}>{icon}</View>
      )}
      <View style={{ flex: 1 }}>
        <Text style={[ts.body, { color: t.ink }]} numberOfLines={2}>{title}</Text>
        {subtitle ? <Text style={[ts.footnote, { color: t.inkSoft, marginTop: 2 }]} numberOfLines={2}>{subtitle}</Text> : null}
      </View>
      {accessory === 'disclosure' && (
        <Svg width={14} height={24} viewBox="0 0 14 24" fill="none" style={styles.cellAccessory}>
          <Path d="M3 5l8 7-8 7" stroke={t.inkTertiary} strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" />
        </Svg>
      )}
      {accessory === 'checkmark' && selected && (
        <Svg width={22} height={22} viewBox="0 0 24 24" fill="none" style={styles.cellAccessory}>
          <Path d="M4 12.5l5.5 5.5L20 7" stroke={t.accentDeep} strokeWidth={2.6} strokeLinecap="round" strokeLinejoin="round" />
        </Svg>
      )}
      {typeof accessory !== 'string' && accessory !== undefined && <View style={styles.cellAccessory}>{accessory}</View>}
    </View>
  );
  return (
    <View>
      {onPress ? (
        <Pressable onPress={onPress} style={({ pressed }) => [pressed && { backgroundColor: t.bgGrouped }]}>
          {inner}
        </Pressable>
      ) : inner}
      {showSeparator && (
        <View style={[styles.cellSep, { backgroundColor: t.line, marginLeft: icon !== undefined ? SPACING.lg + 29 + SPACING.md : SPACING.lg }]} />
      )}
    </View>
  );
}

/** 环形进度（react-native-svg） */
export function RingProgress({
  size = 96,
  stroke = 10,
  progress,
  color,
  trackColor,
  children,
}: {
  size?: number;
  stroke?: number;
  progress: number; // 0-1
  color?: string;
  trackColor?: string;
  children?: React.ReactNode;
}) {
  const t = useThemeTokens();
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const clamped = Math.max(0, Math.min(1, progress));
  return (
    <View style={{ width: size, height: size, alignItems: 'center', justifyContent: 'center' }}>
      <Svg width={size} height={size} style={StyleSheet.absoluteFill}>
        <Circle cx={size / 2} cy={size / 2} r={r} stroke={trackColor ?? t.line} strokeWidth={stroke} fill="none" />
        <Circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke={color ?? t.accent}
          strokeWidth={stroke}
          fill="none"
          strokeLinecap="round"
          strokeDasharray={`${c}`}
          strokeDashoffset={c * (1 - clamped)}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
      </Svg>
      {children}
    </View>
  );
}

/** 简易柱状图 */
export function MiniBars({ data, color }: { data: { label: string; value: number }[]; color?: string }) {
  const t = useThemeTokens();
  const ts = useTextSet();
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <View style={styles.barsRow}>
      {data.map((d) => (
        <View key={d.label} style={styles.barCol}>
          <View style={[styles.barTrack, { backgroundColor: t.surfaceAlt }]}>
            <View
              style={[
                styles.barFill,
                { height: `${Math.round((d.value / max) * 100)}%`, backgroundColor: color ?? t.accent },
              ]}
            />
          </View>
          <Text style={[ts.caption2, { color: t.inkSoft, marginTop: 4 }]}>{d.label}</Text>
        </View>
      ))}
    </View>
  );
}

/** 折线趋势（svg polyline） */
export function Sparkline({ values, width = 280, height = 60, color }: { values: number[]; width?: number; height?: number; color?: string }) {
  const t = useThemeTokens();
  const ts = useTextSet();
  const c = color ?? t.accent;
  if (values.length === 0) {
    return <Text style={[ts.subheadline, { color: t.inkSoft }]}>暂无数据</Text>;
  }
  const max = Math.max(1, ...values);
  const step = values.length > 1 ? width / (values.length - 1) : width;
  const pts = values.map((v, i) => `${i * step},${height - (v / max) * (height - 8) - 4}`).join(' ');
  return (
    <Svg width={width} height={height}>
      <Path d={`M ${pts.split(' ').join(' L ')}`} stroke={c} strokeWidth={2.5} fill="none" strokeLinecap="round" />
      {values.map((v, i) => (
        <Circle key={i} cx={i * step} cy={height - (v / max) * (height - 8) - 4} r={3} fill={c} />
      ))}
    </Svg>
  );
}

/** chevron-back 图标 */
function ChevronBack({ color }: { color: string }) {
  return (
    <Svg width={22} height={22} viewBox="0 0 24 24" fill="none">
      <Path d="M15 5l-7 7 7 7" stroke={color} strokeWidth={2.4} strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

/** 二级页 inline 导航栏：左返回 + 居中标题 + 右操作 */
export function PageHeader({ title, onBack, right }: { title: string; onBack: () => void; right?: React.ReactNode }) {
  const t = useThemeTokens();
  const ts = useTextSet();
  return (
    <View style={styles.header}>
      <Pressable onPress={onBack} hitSlop={10} style={({ pressed }) => [styles.headerBack, pressed && { opacity: 0.5 }]}>
        <ChevronBack color={t.accentDeep} />
      </Pressable>
      <Text style={[ts.headline, styles.headerTitle, { color: t.ink }]} numberOfLines={1}>
        {title}
      </Text>
      <View style={styles.headerRight}>{right}</View>
    </View>
  );
}

/** 一级页 large-title：左对齐大标题 + 可选副标题 */
export function LargeTitleHeader({ title, subtitle, right }: { title: string; subtitle?: string; right?: React.ReactNode }) {
  const t = useThemeTokens();
  const ts = useTextSet();
  return (
    <View style={styles.largeHeader}>
      <View style={{ flex: 1 }}>
        <Text style={[ts.largeTitle, { color: t.ink }]} numberOfLines={1}>{title}</Text>
        {subtitle ? <Text style={[ts.subheadline, { color: t.inkSoft, marginTop: 4 }]}>{subtitle}</Text> : null}
      </View>
      {right}
    </View>
  );
}

/** 空态 */
export function EmptyState({ emoji, text, action }: { emoji: string; text: string; action?: React.ReactNode }) {
  const t = useThemeTokens();
  const ts = useTextSet();
  return (
    <View style={styles.empty}>
      <Text style={styles.emptyEmoji}>{emoji}</Text>
      <Text style={[ts.callout, { color: t.inkSoft, marginBottom: 14, textAlign: 'center' }]}>{text}</Text>
      {action}
    </View>
  );
}

const styles = StyleSheet.create({
  cardBase: { borderRadius: RADIUS.card, padding: SPACING.lg },
  sectionRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: SPACING.xxl, marginBottom: SPACING.sm, gap: 8 },
  chip: { paddingHorizontal: 14, paddingVertical: 7, borderRadius: RADIUS.pill, borderWidth: 1, borderColor: 'transparent' },
  filterRow: { gap: SPACING.sm, paddingVertical: 2 },
  btn: { minHeight: 50, borderRadius: RADIUS.control, alignItems: 'center', justifyContent: 'center', paddingHorizontal: SPACING.lg },
  cellRow: { flexDirection: 'row', alignItems: 'center', minHeight: 54, paddingVertical: 10, gap: SPACING.md },
  cellIcon: { width: 29, height: 29, borderRadius: 7, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  cellAccessory: { marginLeft: SPACING.sm },
  cellSep: { height: StyleSheet.hairlineWidth },
  header: { flexDirection: 'row', alignItems: 'center', height: 44, paddingHorizontal: SPACING.sm, gap: 4 },
  headerBack: { width: 44, height: 44, alignItems: 'flex-start', justifyContent: 'center', paddingLeft: 2 },
  headerTitle: { flex: 1, textAlign: 'center' },
  headerRight: { minWidth: 44, alignItems: 'flex-end' },
  largeHeader: { flexDirection: 'row', alignItems: 'flex-end', paddingTop: SPACING.sm, paddingBottom: SPACING.xs, gap: SPACING.md },
  empty: { alignItems: 'center', paddingVertical: 40, paddingHorizontal: SPACING.xl },
  emptyEmoji: { fontSize: 44, marginBottom: 12 },
  barsRow: { flexDirection: 'row', alignItems: 'flex-end', height: 110 },
  barCol: { flex: 1, alignItems: 'center', marginHorizontal: 3 },
  barTrack: { width: '70%', flex: 1, borderRadius: 8, justifyContent: 'flex-end', overflow: 'hidden' },
  barFill: { width: '100%', borderRadius: 8 },
});

export type { ThemeTokens };
