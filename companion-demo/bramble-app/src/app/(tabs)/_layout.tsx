// 主框架：底部 4 Tab；iOS 26+ 由 UITabBarController 提供原生 Liquid Glass 与选中指示器
import React from 'react';
import { View } from 'react-native';
import { Redirect } from 'expo-router';
import { NativeTabs } from 'expo-router/unstable-native-tabs';
import { useAppState, useTheme } from '@/state/AppState';
import { UnlockToastHost } from '@/components/UnlockToast';

export default function TabsLayout() {
  const { onboarded } = useAppState();
  const t = useTheme();

  if (!onboarded) {
    return <Redirect href="/version-select" />;
  }

  return (
    <View style={{ flex: 1 }}>
      {/* 不设置自绘 tabBar、backgroundColor 或 blurEffect：材质、选中指示器和交互全部交给系统。
          iOS 26+ 自动采用 Liquid Glass；旧系统保留原生 UITabBar 降级。 */}
      <NativeTabs
        backBehavior="initialRoute"
        tintColor={t.tabActive}
        iconColor={{ default: t.inkSoft, selected: t.tabActive }}
        labelStyle={{ default: { color: t.inkSoft }, selected: { color: t.tabActive } }}
        minimizeBehavior="onScrollDown"
        sidebarAdaptable
      >
        <NativeTabs.Trigger name="(home)">
          <NativeTabs.Trigger.Icon sf={{ default: 'house', selected: 'house.fill' }} md="home" />
          <NativeTabs.Trigger.Label>首页</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
        <NativeTabs.Trigger name="(agent)">
          <NativeTabs.Trigger.Icon sf={{ default: 'message', selected: 'message.fill' }} md="chat_bubble" />
          <NativeTabs.Trigger.Label>小棘</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
        <NativeTabs.Trigger name="(journal)">
          <NativeTabs.Trigger.Icon sf={{ default: 'book', selected: 'book.fill' }} md="menu_book" />
          <NativeTabs.Trigger.Label>记录</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
        <NativeTabs.Trigger name="(quest)">
          <NativeTabs.Trigger.Icon sf={{ default: 'map', selected: 'map.fill' }} md="map" />
          <NativeTabs.Trigger.Label>闯关</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
      </NativeTabs>
      <UnlockToastHost />
    </View>
  );
}

