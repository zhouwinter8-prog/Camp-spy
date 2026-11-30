// Liquid Glass 材质内核 —— 对齐 Apple《采用 Liquid Glass》（Adopting Liquid Glass）
// 官方要点落地：
//  · 材质只用于「功能层」：导航（TabBar）、控件（按钮）、浮层（toast/sheet），内容卡片保持实心
//  · regular / clear 两档材质：regular 带环境自适应着色，clear 更通透、用于媒体等强背景之上
//  · 光学模型：背景模糊 → 边缘透镜折射（lensing）→ 镜面高光（specular）→ 环境 tint
//  · 交互时材质「生动呈现」：按压增强折射与光泽，松手弹性回弹
//  · 辅助功能：降低透明度时退化为实心表面；系统减弱动效时关闭按压缩放
//  · 性能：RuntimeEffect 全局单例缓存（对应 GlassEffectContainer 的组合复用思路）
// 渲染路径：
//  · iOS/Android：Skia RuntimeEffect(SkSL) 像素级真折射（sample() 即背后画面）
//  · Web 预览：CSS backdrop-filter 真模糊 + 边缘高光（Skia web 无 BackdropFilter，不能用纯色冒充玻璃）
import React, { useEffect, useMemo, useState } from 'react';
import type { StyleProp, ViewStyle } from 'react-native';
import { AccessibilityInfo, Platform, Pressable, StyleSheet, View } from 'react-native';
import {
  BackdropFilter,
  Blur,
  Canvas,
  Fill,
  Shader,
  Skia,
} from '@shopify/react-native-skia';
import { LinearGradient } from 'expo-linear-gradient';
import { useAppState, useTheme } from '@/state/AppState';
import { RADIUS } from '@/theme';

/** regular：常规导航/控件层；clear：置于媒体等强背景之上的更通透档 */
export type GlassPreset = 'regular' | 'clear';

interface GlassParams {
  blur: number; // 背景高斯模糊半径
  refract: number; // 边缘透镜位移强度（px）
  band: number; // 折射影响带宽度（px）
  tintAlpha: number; // 环境着色浓度
  specAlpha: number; // 边缘高光强度
  topAlpha: number; // 顶部镜面光泽强度
  saturation: number; // 背景饱和度增益（Liquid Glass 的自适应鲜艳感）
}

const PRESETS: Record<GlassPreset, GlassParams> = {
  regular: { blur: 16, refract: 9, band: 18, tintAlpha: 0.12, specAlpha: 0.6, topAlpha: 0.22, saturation: 1.5 },
  clear: { blur: 10, refract: 12, band: 24, tintAlpha: 0.05, specAlpha: 0.75, topAlpha: 0.16, saturation: 1.6 },
};

// SkSL：child 采样即"玻璃背后的画面"；SDF 求圆角矩形距离场做边缘折射与高光
const GLSL = `
uniform float2 uSize;
uniform float uRadius;
uniform float uRefract;
uniform float uBand;
uniform float3 uTint;
uniform float uTintA;
uniform float uSpecA;
uniform float uTopA;
uniform float uPress;
uniform float uSat;

float sdRoundedBox(float2 p, float2 b, float r) {
  float2 q = abs(p) - b + r;
  return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r;
}

half4 main(float2 xy) {
  float2 c = uSize * 0.5;
  float2 p = xy - c;
  float2 b = uSize * 0.5;
  float d = sdRoundedBox(p, b, uRadius);
  if (d > 0.5) return half4(0.0);
  float2 g = normalize(p + float2(1e-4));
  float edge = smoothstep(-uBand, 0.0, d);
  // 1) 透镜折射：把背景采样点沿法线向内推，边缘处内容被弯折；按压时折射增强
  float2 uv = xy - g * edge * uRefract * (1.0 + uPress * 0.6);
  half4 bg = sample(uv);
  // 2) 饱和度增益：玻璃后的内容更鲜活（Apple 材质的自适应着色）
  float luma = dot(bg.rgb, float3(0.299, 0.587, 0.114));
  bg.rgb = clamp(mix(float3(luma), bg.rgb, uSat), 0.0, 1.0);
  // 3) 镜面高光：上缘受光亮、下缘暗，边缘一圈玻璃 rim
  float up = clamp((-p.y / max(b.y, 1.0)) * 0.5 + 0.5, 0.0, 1.0);
  float spec = pow(edge, 1.4) * mix(0.25, 1.0, up);
  float rim = smoothstep(-2.5, -0.5, d) * (0.35 + 0.65 * up);
  // 4) 环境 tint + 高光 + 按压提亮
  float3 col = mix(float3(bg.rgb), uTint, uTintA);
  col += vec3(spec * uSpecA + up * up * uTopA + rim * 0.28);
  col += vec3(uPress * 0.06);
  return half4(col, bg.a);
}
`;

let cachedRuntime: ReturnType<typeof Skia.RuntimeEffect.Make> | null = null;
let runtimeTried = false;

function getRuntime() {
  if (!runtimeTried) {
    runtimeTried = true;
    try {
      cachedRuntime = Skia.RuntimeEffect.Make(GLSL);
    } catch {
      cachedRuntime = null;
    }
  }
  return cachedRuntime;
}

const supportsRealGlass = () => Platform.OS !== 'web' && !!getRuntime();

/** 系统「减弱动态效果」：开启时玻璃不再做按压缩放/折射脉动 */
function useReduceMotion(): boolean {
  const [rm, setRm] = useState(false);
  useEffect(() => {
    let alive = true;
    AccessibilityInfo.isReduceMotionEnabled().then((v) => {
      if (alive) setRm(v);
    }).catch(() => {});
    const sub = AccessibilityInfo.addEventListener('reduceMotionChanged', setRm);
    return () => {
      alive = false;
      sub?.remove?.();
    };
  }, []);
  return rm;
}

/**
 * 液态玻璃表面：对背后内容做「模糊 → 折射扭曲 → 高光/tint」合成，children 渲染在玻璃之上。
 * 降低透明度（App 设置或系统辅助功能）时退化为实心表面 + hairline，保证可读性。
 */
export function LiquidGlass({
  preset = 'regular',
  radius = RADIUS.sheet,
  tint,
  press = 0,
  style,
  children,
}: {
  preset?: GlassPreset;
  radius?: number;
  /** 环境着色色（十六进制），缺省取当前主题 accent */
  tint?: string;
  /** 按压力度 0-1，驱动折射强度与光泽增强 */
  press?: number;
  style?: StyleProp<ViewStyle>;
  children?: React.ReactNode;
}) {
  const { reduceTransparency, motionOn } = useAppState();
  const theme = useTheme();
  const tintColor = tint ?? theme.accent;
  const sysRM = useReduceMotion();
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const params = PRESETS[preset];
  const effectivePress = motionOn && !sysRM ? press : 0;
  const useShader = !reduceTransparency && supportsRealGlass();
  const runtime = useShader ? getRuntime() : null;

  const uniforms = useMemo(() => {
    if (!size) return null;
    const rgb = hexToRgb(tintColor);
    return {
      uSize: [size.w, size.h] as [number, number],
      uRadius: Math.min(radius, Math.min(size.w, size.h) / 2),
      uRefract: params.refract,
      uBand: params.band,
      uTint: rgb,
      uTintA: params.tintAlpha,
      uSpecA: params.specAlpha,
      uTopA: params.topAlpha,
      uPress: effectivePress,
      uSat: params.saturation,
    };
  }, [size, tintColor, radius, params, effectivePress]);

  return (
    <View
      onLayout={(e) => {
        const { width, height } = e.nativeEvent.layout;
        if (width > 0 && height > 0) setSize((s) => (s && s.w === width && s.h === height ? s : { w: width, h: height }));
      }}
      style={[{ borderRadius: radius, overflow: 'hidden' }, style]}
    >
      {reduceTransparency ? (
        /* 辅助功能降级：实心表面，无透明/折射 */
        <View pointerEvents="none" style={StyleSheet.absoluteFill as object}>
          <View style={[StyleSheet.absoluteFill as object, { backgroundColor: mixHex(theme.surface, tintColor, preset === 'clear' ? 0.22 : 0.3) }]} />
          <View style={[StyleSheet.absoluteFill as object, { borderColor: 'rgba(127,127,127,0.28)', borderWidth: StyleSheet.hairlineWidth, borderRadius: radius }]} />
        </View>
      ) : useShader ? (
        size && uniforms && runtime ? (
          <Canvas pointerEvents="none" style={StyleSheet.absoluteFill as object}>
            {/* child = 已模糊的背景，供 shader 的 sample() 折射采样 */}
            <BackdropFilter filter={<Blur blur={params.blur / 2} mode="decal" />}>
              <Shader source={runtime} uniforms={uniforms}>
                <Fill color="rgba(0,0,0,0)" />
              </Shader>
            </BackdropFilter>
          </Canvas>
        ) : null
      ) : Platform.OS === 'web' ? (
        /* Web 预览：CSS backdrop-filter 真模糊 + 饱和增益 + 边缘高光（Skia web 无背景采样） */
        <View pointerEvents="none" style={StyleSheet.absoluteFill as object}>
          <View
            style={[
              StyleSheet.absoluteFill as object,
              {
                backgroundColor: withAlpha(tintColor, preset === 'clear' ? 0.08 : 0.14),
                // RN Web 会把未知样式透传到 DOM；backdropFilter 在浏览器里产生真实背景模糊
                ...({
                  backdropFilter: `blur(${params.blur}px) saturate(${params.saturation})`,
                  WebkitBackdropFilter: `blur(${params.blur}px) saturate(${params.saturation})`,
                } as object),
              },
            ]}
          />
          {/* 玻璃 rim：上缘亮、下缘弱的一圈描边 */}
          <LinearGradient
            pointerEvents="none"
            colors={['rgba(255,255,255,0.75)', 'rgba(255,255,255,0.22)', 'rgba(255,255,255,0.4)']}
            locations={[0, 0.5, 1]}
            style={[StyleSheet.absoluteFill as object, { borderRadius: radius, borderWidth: 1, borderColor: 'transparent' }]}
          />
          {/* 顶光镜面渐隐 */}
          <LinearGradient
            pointerEvents="none"
            colors={[`rgba(255,255,255,${0.3 + effectivePress * 0.12})`, 'rgba(255,255,255,0.05)', 'rgba(255,255,255,0)']}
            locations={[0, 0.4, 1]}
            style={StyleSheet.absoluteFill as object}
          />
        </View>
      ) : (
        /* 原生兜底：shader 编译失败的极旧设备 → 半透明 tint + 描边 */
        <View pointerEvents="none" style={StyleSheet.absoluteFill as object}>
          <View style={[StyleSheet.absoluteFill as object, { backgroundColor: withAlpha(tintColor, preset === 'clear' ? 0.1 : 0.18) }]} />
          <View style={[StyleSheet.absoluteFill as object, { borderColor: 'rgba(255,255,255,0.35)', borderWidth: StyleSheet.hairlineWidth, borderRadius: radius }]} />
        </View>
      )}
      {children}
    </View>
  );
}

/** 可按压的液态玻璃按钮：按下 scale 收缩 + 折射/光泽随 press 增强，松手弹性回弹 */
export function GlassPressable({
  onPress,
  preset = 'regular',
  radius = RADIUS.pill,
  tint,
  style,
  children,
  disabled,
  hitSlop,
}: {
  onPress: () => void;
  preset?: GlassPreset;
  radius?: number;
  tint?: string;
  style?: StyleProp<ViewStyle>;
  children: React.ReactNode;
  disabled?: boolean;
  hitSlop?: number;
}) {
  const { motionOn } = useAppState();
  const sysRM = useReduceMotion();
  const [pressed, setPressed] = useState(false);
  const animate = motionOn && !sysRM;
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      hitSlop={hitSlop}
      onPressIn={() => setPressed(true)}
      onPressOut={() => setPressed(false)}
      style={({ pressed: p }) => [
        { transform: [{ scale: p && !disabled && animate ? 0.965 : 1 }] },
        style,
      ]}
    >
      <LiquidGlass preset={preset} radius={radius} tint={tint} press={pressed && !disabled ? 1 : 0} style={disabled ? { opacity: 0.5 } : undefined}>
        {children}
      </LiquidGlass>
    </Pressable>
  );
}

function hexToRgb(hex: string): [number, number, number] {
  let h = hex.replace('#', '');
  if (h.length === 3) h = h.split('').map((c) => c + c).join('');
  const n = parseInt(h.slice(0, 6), 16);
  if (Number.isNaN(n)) return [0.5, 0.5, 0.5];
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
}

/** 不透明实色混合：降低透明度时玻璃退化为这种实心表面 */
function mixHex(base: string, tint: string, amount: number): string {
  const a = hexToRgb(base);
  const b = hexToRgb(tint);
  const c = a.map((v, i) => Math.round(v * (1 - amount) + b[i] * amount));
  return `rgb(${c[0]},${c[1]},${c[2]})`;
}

function withAlpha(hex: string, a: number): string {
  const [r, g, b] = hexToRgb(hex);
  return `rgba(${Math.round(r * 255)},${Math.round(g * 255)},${Math.round(b * 255)},${a})`;
}
