import { router } from 'expo-router';
import { useState } from 'react';
import { ScrollView } from 'react-native';
import { api } from '../api';
import { Banner, Button, Card, Field, H, P } from '../components/ui';
import { useSettings } from '../settings';

/** Giriş. Token güvenli depoda saklanır; onaylar iz kaydına bu hesapla yazılır. */
export default function LoginScreen() {
  const { settings, save } = useSettings();
  const [apiUrl, setApiUrl] = useState(settings.apiUrl);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    setErr(null);
    save({ ...settings, apiUrl });
    try {
      await api.login(email.trim(), password);
      setPassword('');
      router.replace('/');
    } catch (e) {
      setErr(String(e).replace(/^Error: /, ''));
    } finally {
      setBusy(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={{ padding: 14 }} keyboardShouldPersistTaps="handled">
      <Card>
        <H>Giriş</H>
        <P muted>Hesabınızı yöneticiniz oluşturur. Onaylarınız iz kaydına bu hesapla yazılır.</P>
        <Field label="E-posta" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" />
        <Field label="Parola" value={password} onChangeText={setPassword} secureTextEntry autoComplete="password" />
        <Field label="Sunucu adresi" value={apiUrl} onChangeText={setApiUrl} autoCapitalize="none" keyboardType="url" />
      </Card>
      {err && <Banner tone="red" text={err} />}
      <Button title="Giriş yap" onPress={submit} loading={busy} disabled={!email || !password} />
    </ScrollView>
  );
}
