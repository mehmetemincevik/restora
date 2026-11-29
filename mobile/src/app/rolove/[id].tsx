import { Directory, File, Paths } from 'expo-file-system';
import { useLocalSearchParams } from 'expo-router';
import * as Sharing from 'expo-sharing';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { ScrollView, View } from 'react-native';
import { api, RoloveLink } from '../../api';
import { CORNER_LABELS, isValidQuad, PointPicker, Pt } from '../../components/PointPicker';
import { Banner, Button, Card, Chips, H, P } from '../../components/ui';
import { authHeaders } from '../../settings';
import type { RunResult } from '../../types';

/**
 * Hasar fotoğrafını ölçekli rölöve (DXF) ile eşler. Kullanıcı aynı dört köşeyi (sol-alt, sağ-alt, sağ-üst, sol-üst)
 * önce fotoğrafta, sonra çizimde işaretler; agent homografi ile onaylı hasar kutularını çizime taşır.
 * Varsayım: işaretlenen bölge tek düzlem (bir cephe). Çıktı TASLAK; müellif teyidi gerekir.
 */
export default function RoloveScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [run, setRun] = useState<RunResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [drawingId, setDrawingId] = useState<string | null>(null);
  const [photoId, setPhotoId] = useState<string | null>(null);
  const [pts, setPts] = useState<Record<string, { photo: Pt[]; drawing: Pt[] }>>({});
  const [busy, setBusy] = useState<'gen' | 'pdf' | 'dxf' | null>(null);
  const [result, setResult] = useState<Record<string, { scale: number | null; count: number }> | null>(null);

  const [drawings, setDrawings] = useState<{ id: string; filename: string }[]>([]);
  const load = useCallback(async () => {
    try {
      const r = await api.getRun(id);
      setRun(r);
      // Projenin güncel DXF'leri (analizden sonra yüklenenler dahil)
      const dxf = r.status === 'completed' ? await api.runDrawings(id) : [];
      setDrawings(dxf);
      if (dxf.length) setDrawingId((v) => v ?? dxf[0].id);
    } catch (e) { setErr(String(e)); }
  }, [id]);
  useEffect(() => { void load(); }, [load]);

  const photos = useMemo(() => {
    if (!run) return [];
    const withDamage = new Set(run.damages.filter((d) => d.file_id && d.bbox && d.review.status !== 'rejected').map((d) => d.file_id));
    return run.project.files.filter((f) => withDamage.has(f.id));
  }, [run]);
  useEffect(() => { if (!photoId && photos.length) setPhotoId(photos[0].id); }, [photos, photoId]);

  if (!run) return <View style={{ padding: 14 }}>{err ? <Banner tone="red" text={err} /> : <P>Yükleniyor…</P>}</View>;
  if (run.status !== 'completed') return <View style={{ padding: 14 }}><Banner text="Rölöve işleme, şablon onaylandıktan sonra yapılabilir." /></View>;
  if (!drawings.length) return <View style={{ padding: 14 }}><Banner text="Projede DXF rölöve yok. Proje ekranında 'Çizim yükle' ile .dxf dosyasını ekleyip bu ekrana geri dönün; analizi yeniden başlatmanız gerekmez." /></View>;
  if (!photos.length) return <View style={{ padding: 14 }}><Banner text="Onaylı ve kutulu hasarı olan fotoğraf yok." /></View>;

  const cur = (photoId && pts[photoId]) || { photo: [], drawing: [] };
  const setCur = (k: 'photo' | 'drawing', v: Pt[]) => photoId && setPts((s) => ({ ...s, [photoId]: { ...cur, [k]: v } }));
  const links: RoloveLink[] = Object.entries(pts)
    .filter(([, v]) => v.photo.length === 4 && v.drawing.length === 4)
    .map(([pid, v]) => ({ photo_file_id: pid, drawing_file_id: drawingId!, photo_pts: v.photo, drawing_pts: v.drawing }));
  const badQuad = (cur.photo.length === 4 && !isValidQuad(cur.photo)) || (cur.drawing.length === 4 && !isValidQuad(cur.drawing));
  const next = (arr: Pt[]) => (arr.length < 4 ? `Sıradaki nokta: ${arr.length + 1} (${CORNER_LABELS[arr.length]})` : '4 nokta tamam.');

  const generate = async () => {
    setBusy('gen'); setErr(null);
    try { setResult(await api.makeRolove(id, links)); } catch (e) { setErr(`Rölöve işlenemedi: ${String(e)}`); } finally { setBusy(null); }
  };
  const open = async (ext: 'pdf' | 'dxf') => {
    if (!drawingId) return;
    setBusy(ext);
    try {
      const dir = new Directory(Paths.cache, 'restora');
      if (!dir.exists) dir.create({ intermediates: true, idempotent: true });
      const dest = new File(dir, `restora_rolove_${drawingId.slice(0, 8)}.${ext}`);
      const file = await File.downloadFileAsync(api.roloveUrl(id, drawingId, ext), dest, { idempotent: true, headers: authHeaders() });
      if (ext === 'pdf' && (await File.canPreview(file))) await File.preview(file, { title: 'RESTORA rölöve paftası (TASLAK)' });
      else await Sharing.shareAsync(file.uri, { mimeType: ext === 'pdf' ? 'application/pdf' : 'application/dxf' });
    } catch (e) { setErr(`Dosya açılamadı: ${String(e)}`); } finally { setBusy(null); }
  };
  const res = drawingId && result?.[drawingId];

  return (
    <ScrollView contentContainerStyle={{ padding: 14 }}>
      {err && <Banner tone="red" text={err} />}
      <Banner text="Aynı dört köşeyi aynı sırayla işaretleyin: 1 sol-alt, 2 sağ-alt, 3 sağ-üst, 4 sol-üst (ör. cephenin köşeleri). Bölge tek düzlem varsayılır; sonuç TASLAK'tır." />

      {drawings.length > 1 && (
        <Card><H>Rölöve</H><Chips options={drawings.map((d) => ({ value: d.id, label: d.filename }))} value={drawingId} onChange={(v) => { setDrawingId(v); setPts({}); setResult(null); }} /></Card>
      )}
      <Card>
        <H>Fotoğraf</H>
        <Chips options={photos.map((p) => ({ value: p.id, label: `${p.filename}${pts[p.id]?.photo.length === 4 && pts[p.id]?.drawing.length === 4 ? ' ✓' : ''}` }))} value={photoId} onChange={setPhotoId} />
      </Card>

      {photoId && (
        <>
          <Card>
            <H>1) Fotoğrafta 4 nokta</H>
            <P muted>{next(cur.photo)}</P>
            <PointPicker source={api.fileSource(photoId)} points={cur.photo} onChange={(v) => setCur('photo', v)} color="#E65100" />
            <Button title="Fotoğraf noktalarını sıfırla" kind="secondary" onPress={() => setCur('photo', [])} disabled={!cur.photo.length} />
          </Card>
          <Card>
            <H>2) Rölövede aynı 4 nokta</H>
            <P muted>{next(cur.drawing)}</P>
            {drawingId && <PointPicker source={api.drawingSource(id, drawingId)} points={cur.drawing} onChange={(v) => setCur('drawing', v)} />}
            <Button title="Rölöve noktalarını sıfırla" kind="secondary" onPress={() => setCur('drawing', [])} disabled={!cur.drawing.length} />
          </Card>
        </>
      )}

      {badQuad && <Banner tone="red" text="Noktalar kesişiyor ya da sıra karışık. Sırayı 1 sol-alt → 2 sağ-alt → 3 sağ-üst → 4 sol-üst olarak tekrar işaretleyin." />}

      <Card>
        <H>3) Paftayı üret</H>
        <P muted>{links.length} fotoğraf eşlendi.</P>
        <Button title="Hasarları rölöveye işle" onPress={generate} loading={busy === 'gen'} disabled={!links.length || badQuad} />
        {res ? (
          <View style={{ marginTop: 8 }}>
            <P>{res.count} hasar işlendi • Ölçek: {res.scale ? `1/${res.scale}` : 'belirsiz (DXF birimi tanımsız)'}</P>
            <Button title="Paftayı aç (PDF, A1)" onPress={() => open('pdf')} loading={busy === 'pdf'} />
            <Button title="DXF'i paylaş (CAD için)" kind="secondary" onPress={() => open('dxf')} loading={busy === 'dxf'} />
          </View>
        ) : null}
      </Card>
    </ScrollView>
  );
}
