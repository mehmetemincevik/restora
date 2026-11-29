import { useState } from 'react';
import { Alert, Text, View } from 'react-native';
import { api } from '../api';
import { C } from '../theme';
import type { ProjectDetail, ProjectMemberView } from '../types';
import { Banner, Button, Card, Field, H, P } from './ui';

const ROLE_TR = { admin: 'yönetici', mimar: 'mimar', izleyici: 'izleyici' } as const;

/**
 * Proje üyeleri. Herkes listeyi görür; ekleme/çıkarma yalnız proje sahibi veya yönetici.
 * Üyenin yapabilecekleri genel rolüne bağlı (izleyici üye yalnız okur).
 */
export function ProjectMembers({ project, onChanged }: { project: ProjectDetail; onChanged: () => void }) {
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const canManage = project.myAccess === 'owner' || project.myAccess === 'admin';
  const members = project.members ?? [];

  const add = async () => {
    if (!email.trim()) return;
    setBusy(true); setErr(null);
    try { await api.addMember(project.id, email.trim()); setEmail(''); onChanged(); } catch (e) { setErr(String(e)); } finally { setBusy(false); }
  };
  const remove = (m: ProjectMemberView) =>
    Alert.alert('Üyeyi çıkar', `${m.name} bu projeye artık erişemeyecek.`, [
      { text: 'Vazgeç', style: 'cancel' },
      { text: 'Çıkar', style: 'destructive', onPress: async () => {
        try { await api.removeMember(project.id, m.userId); onChanged(); } catch (e) { setErr(String(e)); }
      } },
    ]);

  return (
    <Card>
      <H>Proje ekibi ({members.length})</H>
      {err && <Banner tone="red" text={err} />}
      {members.length === 0 && <P muted>Sahibi olmayan eski proje: yalnız yöneticiler görür.</P>}
      {members.map((m) => (
        <View key={m.userId} style={{ flexDirection: 'row', alignItems: 'center', paddingVertical: 4 }}>
          <View style={{ flex: 1 }}>
            <P>{m.name}{m.role === 'owner' ? ' • sahip' : ''}{!m.active ? ' (kapalı hesap)' : ''}</P>
            <P muted>{m.email} • {m.userRole ? ROLE_TR[m.userRole] : '?'}</P>
          </View>
          {canManage && m.role !== 'owner' && (
            <Text style={{ color: C.red, padding: 6 }} onPress={() => remove(m)}>Çıkar</Text>
          )}
        </View>
      ))}
      {canManage && (
        <>
          <Field label="Üye ekle (e-posta)" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" placeholder="ad@ornek.com" />
          <Button title="Ekle" kind="secondary" onPress={add} loading={busy} disabled={!email.trim()} />
          <P muted>Kullanıcı önce yönetici tarafından oluşturulmuş olmalı. İzleyici rolündeki üye yalnız görüntüler.</P>
        </>
      )}
    </Card>
  );
}
