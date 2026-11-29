import { router, Stack } from 'expo-router';
import { useEffect, useRef } from 'react';
import { StatusBar } from 'expo-status-bar';
import { SettingsProvider, useSettings } from '../settings';
import { C } from '../theme';

/** Oturum düşerse (çıkış veya 401) giriş ekranına götürür. */
function SessionWatcher() {
  const { session, ready } = useSettings();
  const had = useRef(false);
  useEffect(() => {
    if (!ready) return;
    if (session) had.current = true;
    else if (had.current) { had.current = false; router.replace('/login'); }
  }, [session, ready]);
  return null;
}

export default function RootLayout() {
  return (
    <SettingsProvider>
      <SessionWatcher />
      <StatusBar style="light" />
      <Stack screenOptions={{ headerStyle: { backgroundColor: C.stone }, headerTintColor: C.white, contentStyle: { backgroundColor: C.sand } }}>
        <Stack.Screen name="index" options={{ title: 'RESTORA' }} />
        <Stack.Screen name="settings" options={{ title: 'Ayarlar' }} />
        <Stack.Screen name="users" options={{ title: 'Kullanıcılar' }} />
        <Stack.Screen name="login" options={{ title: 'Giriş', headerBackVisible: false }} />
        <Stack.Screen name="new-project" options={{ title: 'Yeni proje' }} />
        <Stack.Screen name="project/[id]" options={{ title: 'Proje' }} />
        <Stack.Screen name="run/[id]" options={{ title: 'Analiz' }} />
        <Stack.Screen name="rolove/[id]" options={{ title: 'Rölöveye işle' }} />
      </Stack>
    </SettingsProvider>
  );
}
