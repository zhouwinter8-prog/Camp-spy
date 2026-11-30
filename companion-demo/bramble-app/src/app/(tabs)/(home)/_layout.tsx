import { Stack } from 'expo-router';
import { useAppState } from '@/state/AppState';
import { getTheme } from '@/theme';

export default function HomeStack() {
  const { appVersion } = useAppState();
  const t = getTheme(appVersion);
  return (
    <Stack
      screenOptions={{
        headerShown: false,
        contentStyle: { backgroundColor: t.bg },
        animation: 'slide_from_right',
      }}
    />
  );
}
