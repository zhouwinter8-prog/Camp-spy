// iOS 原生账户菜单：SwiftUI Menu + Picker + Liquid Glass 按钮
import React from 'react';
import { Image as RNImage } from 'react-native';
import { useRouter } from 'expo-router';
import { Button, Host, Image as SwiftImage, Menu, Picker, RNHostView, Section, Text as SwiftText } from '@expo/ui/swift-ui';
import { buttonBorderShape, buttonStyle, clipShape, controlSize, tag, tint } from '@expo/ui/swift-ui/modifiers';
import { useAppState } from '@/state/AppState';
import { useThemeTokens } from '@/components/ui';
import type { Appearance, AppVersion } from '@/types';

export default function AccountMenu() {
  const router = useRouter();
  const t = useThemeTokens();
  const { appVersion, setAppVersion, appearance, setAppearance, colorScheme, profile } = useAppState();

  return (
    <Host matchContents colorScheme={colorScheme} style={{ width: 48, height: 48 }}>
      <Menu
        label={
          profile.avatarUri ? (
            <RNHostView matchContents>
              <RNImage source={{ uri: profile.avatarUri }} style={{ width: 32, height: 32, borderRadius: 16 }} resizeMode="cover" />
            </RNHostView>
          ) : (
            <SwiftImage systemName="person.crop.circle.fill" size={30} color={t.accentDeep} />
          )
        }
        modifiers={[buttonStyle('glass'), buttonBorderShape('circle'), clipShape('circle'), controlSize('large'), tint(t.accentDeep)]}
      >
        <Section title={profile.nickname}>
          <Button label="个人资料" systemImage="person.crop.circle" onPress={() => router.push('/(account)')} />
          <Button label="全部设置" systemImage="gearshape" onPress={() => router.push('/(account)/settings')} />
        </Section>
        <Section title="外观与模式">
          <Picker<Appearance>
            label="外观"
            systemImage="circle.lefthalf.filled"
            selection={appearance}
            onSelectionChange={setAppearance}
          >
            <SwiftText modifiers={[tag('system')]}>跟随系统</SwiftText>
            <SwiftText modifiers={[tag('light')]}>浅色</SwiftText>
            <SwiftText modifiers={[tag('dark')]}>深色</SwiftText>
          </Picker>
          <Picker<AppVersion>
            label="使用模式"
            systemImage="person.2"
            selection={appVersion}
            onSelectionChange={setAppVersion}
          >
            <SwiftText modifiers={[tag('teen')]}>青少年版</SwiftText>
            <SwiftText modifiers={[tag('adult')]}>成人版</SwiftText>
          </Picker>
        </Section>
      </Menu>
    </Host>
  );
}
