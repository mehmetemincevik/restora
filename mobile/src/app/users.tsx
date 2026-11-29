import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { Alert, Pressable, ScrollView, Text, View } from 'react-native';
import { api, ManagedUser, Role } from '../api';
import { Banner, Button, Card, Field, H, P } from '../components/ui';
import { useSettings } from '../settings';
import { C } from '../theme';

const ROLES: { id: Role; label: string; hint: string }[] = [
  { id: 'mimar', label: 'Mimar', hint: 'proje açar, yükler, onay verir' },
  { id: 'izleyici', label: 'İzleyici', hint: 'yalnız okur' },
  { id: 'admin', label: 'Yönetici', hint: 'her şey + kullanıcılar' },
];

function RolePicker({ value, onChange }: { value: Role; onChange: (r: Role) => void }) {
  return (
    <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>
      {ROLES.map((r) => (
        <Pressable key={r.id} onPress={() => onChange(r.id)}
          style={{ paddingVertical: 6, paddingHorizontal: 10, borderRadius: 14, borderWidth: 1, borderColor: value === r.id ? C.terra : C.grey, backgroundColor: value === r.id ? C.terra : 'transparent' }}>
          <Text style={{ color: value === r.id ? C.white : C.stone }}>{r.label}</Text>
        </Pressable>
      ))}
    </View>
  );
}

/** Yönetici için kullanıcı ekleme, rol değiştirme, hesap kapatma/açma, parola sıfırlama. */
export default function UsersScreen() {
  const { session } = useSettings();
  const [items, setItems] = useState<ManagedUser[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [email, setEmail] = useState('');
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<Role>('mimar');
  const [busy, setBusy] = useState(false);
  const [resetFor, setResetFor] = useState<string | null>(null);
  const [newPw, setNewPw] = useState('');

  const load = useCallback(async () => {
    try { setItems(await api.listUsers()); setErr(null); } catch (e) { setErr(String(e).replace(/^Error: /, '')); }
  }, []);
  useFocusEffect(useCallback(() => { void load(); }, [load]));

  if (session?.user.role !== 'admin') return <View style={{ padding: 14 }}><Banner tone="red" text="Bu ekran yalnız yöneticiler içindir." /></View>;

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true); setErr(null); setMsg(null);
    try { await fn(); setMsg(ok); await load(); } catch (e) { setErr(String(e).replace(/^Error: /, '')); } finally { setBusy(false); }
  };

  const create = () => run(async () => {
    await api.createUser({ email: email.trim(), name: name.trim(), password, role });
    setEmail(''); setName(''); setPassword(''); setRole('mimar');
  }, 'Kullanıcı eklendi. E-posta ve parolayı kişiye güvenli bir yoldan iletin.');

  const toggle = (u: ManagedUser) => {
    const go = () => run(() => api.updateUser(u.id, { active: !u.active }), u.active ? `${u.name} kapatıldı; oturumu hemen düştü.` : `${u.name} yeniden açıldı.`);
    if (u.active) Alert.alert('Hesap kapatılsın mı?', `${u.name} artık giriş yapamaz. İz kaydındaki onayları silinmez.`, [{ text: 'Vazgeç', style: 'cancel' }, { text: 'Kapat', style: 'destructive', onPress: go }]);
    else void go();
  };

  return (
    <ScrollView contentContainerStyle={{ padding: 14 }} keyboardShouldPersistTaps="handled">
      {err && <Banner tone="red" text={err} />}
      {msg && <Banner tone="green" text={msg} />}
      <Card>
        <H>Yeni kullanıcı</H>
        <Field label="E-posta" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" />
        <Field label="Ad soyad (iz kaydında görünür)" value={name} onChangeText={setName} />
        <Field label="Geçici parola (en az 10 karakter)" value={password} onChangeText={setPassword} secureTextEntry />
        <P muted>Rol</P>
        <RolePicker value={role} onChange={setRole} />
        <P muted>{ROLES.find((r) => r.id === role)?.hint}</P>
        <Button title="Ekle" onPress={create} loading={busy} disabled={!email || name.length < 2 || password.length < 10} />
      </Card>

      <H>Kullanıcılar ({items.length})</H>
      {items.map((u) => {
        const me = u.id === session.user.id;
        return (
          <Card key={u.id}>
            <Text style={{ fontWeight: '700', color: u.active ? C.stone : C.grey }}>{u.name}{me ? ' (siz)' : ''}{u.active ? '' : ' — KAPALI'}</Text>
            <P muted>{u.email}</P>
            <RolePicker value={u.role} onChange={(r) => (me && r !== 'admin' ? setErr('Kendi yönetici rolünüzü kaldıramazsınız.') : void run(() => api.updateUser(u.id, { role: r }), `${u.name}: rol ${r}.`))} />
            {!me && <Button title={u.active ? 'Hesabı kapat' : 'Hesabı aç'} kind={u.active ? 'danger' : 'secondary'} onPress={() => toggle(u)} />}
            {resetFor === u.id ? (
              <View>
                <Field label="Yeni parola (en az 10 karakter)" value={newPw} onChangeText={setNewPw} secureTextEntry />
                <Button title="Parolayı değiştir" disabled={newPw.length < 10} loading={busy}
                  onPress={() => run(async () => { await api.updateUser(u.id, { password: newPw }); setNewPw(''); setResetFor(null); }, `${u.name}: parola değişti.`)} />
              </View>
            ) : (
              <Text style={{ color: C.terra, paddingVertical: 6 }} onPress={() => { setResetFor(u.id); setNewPw(''); }}>Parola sıfırla</Text>
            )}
          </Card>
        );
      })}
    </ScrollView>
  );
}
