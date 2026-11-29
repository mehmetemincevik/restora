import { router } from 'expo-router';
import { useState } from 'react';
import { ScrollView } from 'react-native';
import { api } from '../api';
import { Banner, Button, Card, Field, P } from '../components/ui';
import { useSettings } from '../settings';

export default function SettingsScreen() {
  const { settings, save, session } = useSettings();
  const [apiUrl, setApiUrl] = useState(settings.apiUrl);
  const [user, setUser] = useState(settings.user);
  const [msg, setMsg] = useState<string | null>(null);

  const test = async () => {
    save({ apiUrl, user });
    try {
      const h = await api.health();
      setMsg(`Bağlantı tamam. Agent modu: ${h.agent?.llm_mode ?? 'bilinmiyor'}`);
    } catch (e) {
      setMsg(`Bağlanamadı: ${String(e)}`);
    }
  };

  return (
    <ScrollView contentContainerStyle={{ padding: 14 }}>
      <Card>
        {session ? (
          <P>Giriş yapan: {session.user.name} ({session.user.email}) • rol: {session.user.role}</P>
        ) : (
          <Field label="Adınız (yalnız kimlik doğrulaması kapalı sunucuda kullanılır)" value={user} onChangeText={setUser} placeholder="ör. Mimar Ayşe Yılmaz" />
        )}
        <Field label="API adresi" value={apiUrl} onChangeText={setApiUrl} autoCapitalize="none" keyboardType="url" />
        <P muted>Telefonda test ederken bilgisayarınızın yerel ağ IP'sini yazın (ör. http://192.168.1.10:3000). "localhost" telefonda çalışmaz.</P>
      </Card>
      {msg && <Banner text={msg} tone={msg.startsWith('Bağlantı') ? 'green' : 'red'} />}
      <Button title="Kaydet ve bağlantıyı dene" onPress={test} />
      {session?.user.role === 'admin' && <Button title="Kullanıcıları yönet" kind="secondary" onPress={() => router.push('/users')} />}
      {session && <Button title="Çıkış yap" kind="secondary" onPress={() => api.logout()} />}
      <Button title="Kapat" kind="secondary" onPress={() => { save({ apiUrl, user }); router.back(); }} />
    </ScrollView>
  );
}
