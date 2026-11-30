// Dynamic Type：读取系统首选字号，映射到 iOS 文字档位（0=Default … 11=AX5）
import { useEffect, useState } from 'react';
import { Dimensions, PixelRatio } from 'react-native';
import { useAppState } from '@/state/AppState';
import { resolveText } from '@/theme';
import type { TextTier } from '@/theme';
import type { TextStyle } from 'react-native';

/**
 * RN 没有直接暴露 preferredFontCategory，用 PixelRatio.getFontScale()
 * （iOS 上等于 scaledFontSize / 默认字号的比值）反推档位；
 * 再叠加用户「加大字号」偏好。
 */
const RATIO_TO_LEVEL: [number, number][] = [
  [1.03, 0], [1.12, 1], [1.18, 2], [1.24, 3], [1.30, 4], [1.36, 5],
  [1.53, 6], [1.71, 7], [1.89, 8], [2.06, 9], [2.24, 10], [2.41, 11],
];

export function detectScaleLevel(): number {
  let ratio = 1;
  try {
    const s = PixelRatio.getFontScale();
    if (Number.isFinite(s) && s > 0) ratio = Math.max(1, Math.min(2.6, s));
  } catch {
    ratio = 1;
  }
  for (const [r, level] of RATIO_TO_LEVEL) {
    if (ratio <= r + 0.001) return level;
  }
  return 11;
}

/** 当前文字档位（含用户在设置里额外加的一档） */
export function useTypeLevel(): number {
  const { extraTypeSteps } = useAppState();
  const [level, setLevel] = useState(() => Math.min(11, detectScaleLevel() + extraTypeSteps));
  useEffect(() => {
    const sub = Dimensions.addEventListener('change', () => {
      setLevel(Math.min(11, detectScaleLevel() + extraTypeSteps));
    });
    setLevel(Math.min(11, detectScaleLevel() + extraTypeSteps));
    return () => sub.remove();
  }, [extraTypeSteps]);
  return level;
}

/** 组件内取一个自适应 TextStyle：useAdaptiveText('body') */
export function useAdaptiveText(tier: TextTier): TextStyle {
  const level = useTypeLevel();
  return resolveText(tier, level);
}

/** 供非 hook 场景批量解析整套阶梯 */
export function resolveAllTiers(level: number): Record<TextTier, TextStyle> {
  const tiers: TextTier[] = ['largeTitle', 'title1', 'title2', 'title3', 'headline', 'body', 'callout', 'subheadline', 'footnote', 'caption', 'caption2'];
  const out = {} as Record<TextTier, TextStyle>;
  tiers.forEach((t) => { out[t] = resolveText(t, level); });
  return out;
}
