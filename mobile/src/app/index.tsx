import { Link, router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { FlatList, Pressable, RefreshControl, Text, View } from 'react-native';
import { api } from '../api';
import { Banner, Button, Card, H, P } from '../components/ui';
import { useSettings } from '../settings';
import { C } from '../theme';
import type { Project } from '../types';

export default function Home() {
  const { settings, session, ready } = useSettings();
  const [items, setItems] = useState<Project[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [mode, setMode] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const h = await api.health();
      setMode(h.agent?.llm_mode ?? null);
      if (h.auth !== 'off' && !session) { router.replace('/login'); return; }
      const ps = await api.listProjects();
      setItems(ps);
      setErr(null);
    } catch (e) {
      setErr(`Sunucuya ulaşılamadı (${settings.apiUrl}). Ayarlardan adresi kontrol edin. ${String(e)}`);
    } finally {
      setLoading(false);
    }
  }, [settings.apiUrl, session]);
  useFocusEffect(useCallback(() => { if (ready) void load(); }, [load, ready]));

  return (
    <View style={{ flex: 1, padding: 14 }}>
      {session && <P muted>{session.user.name} • {session.user.role === 'izleyici' ? 'izleyici (onay veremez)' : session.user.role}</P>}
      {mode === 'mock' && <Banner text="Agent MOCK modda: sabit örnek cevaplar. Gerçek analiz için agent/.env içinde LLM_MODE=openrouter." />}
      {err && <Banner tone="red" text={err} />}
      <Button title="+ Yeni proje" onPress={() => router.push('/new-project')} />
      <FlatList
        data={items}
        keyExtractor={(p) => p.id}
        refreshControl={<RefreshControl refreshing={loading} onRefresh={load} />}
        ListEmptyComponent={!loading ? <P muted>Henüz proje yok.</P> : undefined}
        renderItem={({ item }) => (
          <Pressable onPress={() => router.push({ pathname: '/project/[id]', params: { id: item.id } })}>
            <Card>
              <H>{item.name}</H>
              <P muted>{item.locationLabel ?? `${item.lat.toFixed(4)}, ${item.lon.toFixed(4)}`}</P>
              <P>{item.currentUse ?? '—'} → {item.targetUse ?? '—'}</P>
            </Card>
          </Pressable>
        )}
        style={{ marginTop: 10 }}
      />
      <Link href="/settings" style={{ textAlign: 'center', color: C.terra, padding: 10 }}>Ayarlar</Link>
      <Text style={{ textAlign: 'center', color: C.grey, fontSize: 11 }}>Çıktılar öneridir; müellif, mühendis ve kurul onayı gerekir.</Text>
    </View>
  );
}
