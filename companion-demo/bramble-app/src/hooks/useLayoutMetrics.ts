// 响应式布局度量：窄屏保持原密度；宽档（平板或窗口 ≥700pt，覆盖未来双屏展开态）限宽居中 + 网格增列
import { Platform, useWindowDimensions } from 'react-native';
import type { LayoutMetrics } from '@/types';

const WIDE_THRESHOLD = 700;
const CONTENT_MAX_WIDTH = 640;

export function useLayoutMetrics(): LayoutMetrics {
  const { width } = useWindowDimensions();
  const isPad = Platform.OS === 'ios' && (Platform as { isPad?: boolean }).isPad === true;
  const isWide = width >= WIDE_THRESHOLD || isPad;
  return {
    windowWidth: width,
    isWide,
    contentMaxWidth: isWide ? CONTENT_MAX_WIDTH : width,
    gridExtraCols: isWide ? 1 : 0,
  };
}
