// 统一计算"悬浮 TabBar 在页面底部占掉的垂直空间"
// 页面用它做 paddingBottom / 输入栏抬升量，保证任何机型内容与胶囊不重叠。
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { TAB_BAR_BOTTOM_GAP, TAB_BAR_HEIGHT } from '@/theme/tabBar';

/** TabBar 胶囊上沿到屏幕底部的距离 */
export function useTabBarSpace(): number {
  const insets = useSafeAreaInsets();
  return Math.max(insets.bottom, TAB_BAR_BOTTOM_GAP) + TAB_BAR_HEIGHT;
}
