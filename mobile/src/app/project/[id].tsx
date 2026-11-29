import * as DocumentPicker from 'expo-document-picker';
import * as ImagePicker from 'expo-image-picker';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { useCallback, useState } from 'react';
import { Image, Platform, ScrollView, Text, View } from 'react-native';
import { api } from '../../api';
import { ProjectMembers } from '../../components/ProjectMembers';
import { Banner, Button, Card, Chips, H, P } from '../../components/ui';
import { C } from '../../theme';
import type { FileKind, ProjectDetail } from '../../types';

const KIND_TR: Record<FileKind, string> = {
  facade_photo: 'Cephe', detail_photo: 'Detay', damage_photo: 'Hasar', drawing_dxf: 'DXF çizim', drawing_image: 'Çizim (görsel)', drawing_pdf: 'Çizim (PDF)', other: 'Diğer',
};
const isImage = (name: string) => /\.(jpe?g|png|webp|heic)$/i.test(name);

export default function ProjectScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [p, setP] = useState<ProjectDetail | null>(null);
  const [kind, setKind] = useState<FileKind>('facade_photo');
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    try { setP(await api.getProject(id)); setErr(null); } catch (e) { setErr(String(e)); }
  }, [id]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));

  const upload = async (uris: string[], k: FileKind, names?: string[]) => {
    if (!uris.length) return;
    setBusy('upload');
    try { await api.upload(id, uris, k, names); await load(); } catch (e) { setErr(`Yükleme hatası: ${String(e)}`); } finally { setBusy(null); }
  };

  const camera = async (k: FileKind) => {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) return setErr('Kamera izni verilmedi.');
    const r = await ImagePicker.launchCameraAsync({ quality: 0.8 });
    if (!r.canceled) await upload(r.assets.map((a) => a.uri), k);
  };

  const gallery = async () => {
    const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], allowsMultipleSelection: true, quality: 0.8 });
    if (!r.canceled) await upload(r.assets.map((a) => a.uri), kind);
  };

  const drawings = async () => {
    // Android'de (özellikle Expo Go) önbelleğe kopyalanan dosya expo-file-system tarafından okunamıyor
    // ("Missing READ permission"); content:// URI ise doğrudan okunabiliyor. iOS'ta kopya gerekli.
    const r = await DocumentPicker.getDocumentAsync({ multiple: true, copyToCacheDirectory: Platform.OS !== 'android', type: ['application/pdf', 'image/*', '*/*'] });
    if (r.canceled) return;
    // Tür önce dosya adından, sonra MIME'dan; tanınmayan dosya sessizce atlanmaz, kullanıcıya söylenir.
    // Android bazı indirmelerde uzantıyı düşürür veya .txt ekler; gönderirken doğru uzantıyı ekliyoruz.
    const groups: Partial<Record<FileKind, { uri: string; name: string }[]>> = {};
    const skipped: string[] = [];
    for (const a of r.assets) {
      const name = a.name ?? '';
      const mime = (a.mimeType ?? '').toLowerCase();
      const base = name.replace(/\.(txt|bin)$/i, '');
      let k: FileKind | null = null;
      if (/\.dxf$/i.test(base) || mime.includes('dxf')) k = 'drawing_dxf';
      else if (/\.pdf$/i.test(name) || mime === 'application/pdf') k = 'drawing_pdf';
      else if (isImage(name) || mime.startsWith('image/')) k = 'drawing_image';
      if (!k) { skipped.push(`${name || 'adsız'} (${mime || 'tür ?'})`); continue; }
      const ext = k === 'drawing_dxf' ? '.dxf' : k === 'drawing_pdf' ? '.pdf' : '';
      const fixed = ext && !base.toLowerCase().endsWith(ext) ? `${base || 'cizim'}${ext}` : base || name;
      (groups[k] ??= []).push({ uri: a.uri, name: fixed });
    }
    if (skipped.length) setErr(`Tanınmayan dosya atlandı: ${skipped.join(', ')}. DXF, PDF veya görsel seçin.`);
    for (const [k, items] of Object.entries(groups)) await upload(items!.map((x) => x.uri), k as FileKind, items!.map((x) => x.name));
  };

  const start = async () => {
    setBusy('run');
    try {
      const run = await api.startRun(id);
      router.push({ pathname: '/run/[id]', params: { id: run.id } });
    } catch (e) { setErr(String(e)); } finally { setBusy(null); }
  };

  if (!p) return <View style={{ padding: 14 }}>{err ? <Banner tone="red" text={err} /> : <P>Yükleniyor…</P>}</View>;
  const photos = p.files.filter((f) => isImage(f.filename) && f.kind !== 'drawing_image');
  return (
    <ScrollView contentContainerStyle={{ padding: 14 }}>
      {err && <Banner tone="red" text={err} />}
      <Card>
        <H>{p.name}</H>
        <P muted>{p.locationLabel ?? `${p.lat}, ${p.lon}`} • {p.registrationGroup ? `${p.registrationGroup}. grup` : 'grup ?'} • {p.sit ?? 'sit ?'}</P>
        <P>{p.currentUse ?? '—'} → {p.targetUse ?? '—'}</P>
      </Card>

      <Card>
        <H>Saha fotoğrafları ({photos.length})</H>
        <Button title="📷 Cephe fotoğrafı çek" onPress={() => camera('facade_photo')} loading={busy === 'upload'} />
        <Button title="📷 Hasar / detay fotoğrafı çek" kind="secondary" onPress={() => camera('damage_photo')} />
        <Text style={{ color: C.grey, marginTop: 8 }}>Galeriden eklenecek türü seçin:</Text>
        <Chips<FileKind> value={kind} onChange={setKind} options={[{ value: 'facade_photo', label: 'Cephe' }, { value: 'damage_photo', label: 'Hasar' }, { value: 'detail_photo', label: 'Detay' }]} />
        <Button title="Galeriden seç" kind="secondary" onPress={gallery} />
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
          {photos.map((f) => (
            <View key={f.id}>
              <Image source={api.fileSource(f.id)} style={{ width: 96, height: 72, borderRadius: 6 }} />
              <Text style={{ fontSize: 11, color: C.grey }}>{KIND_TR[f.kind ?? 'other']}</Text>
            </View>
          ))}
        </View>
      </Card>

      <Card>
        <H>Rölöve / çizimler</H>
        <Button title="Çizim yükle (DXF, PDF, PNG)" kind="secondary" onPress={drawings} />
        {p.files.filter((f) => !photos.includes(f)).map((f) => <P key={f.id}>• {f.filename} ({KIND_TR[f.kind ?? 'other']})</P>)}
      </Card>

      <Button title="Analizi başlat" onPress={start} disabled={!photos.length} loading={busy === 'run'} />
      {!photos.length && <P muted>Analiz için en az bir fotoğraf gerekli.</P>}

      {p.runs.length > 0 && (
        <Card style={{ marginTop: 12 }}>
          <H>Önceki analizler</H>
          {p.runs.map((r) => (
            <Text key={r.id} style={{ color: C.terra, paddingVertical: 6 }} onPress={() => router.push({ pathname: '/run/[id]', params: { id: r.id } })}>
              {new Date(r.createdAt).toLocaleString('tr-TR')} — {r.status}
            </Text>
          ))}
        </Card>
      )}
      <ProjectMembers project={p} onChanged={load} />
      <Card>
        <H>İz kaydı</H>
        {p.audit.slice(-8).map((a) => <P key={a.id} muted>{new Date(a.createdAt).toLocaleTimeString('tr-TR')} • {a.actor} • {a.action}</P>)}
      </Card>
    </ScrollView>
  );
}
