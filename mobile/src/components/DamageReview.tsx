import { useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { api } from '../api';
import { C, SEVERITY_COLORS } from '../theme';
import type { BBox, Damage, DamageEdit, NewDamage, RunResult } from '../types';
import { boxFromCorners, DamageOverlay } from './DamageOverlay';
import { Button, Card, Chips, H, P } from './ui';

/** Onay 1: her hasarı kabul/ret/şiddet düzeltme; eksik hasar ekleme. */
export function DamageReview({ run, onSubmitted }: { run: RunResult; onSubmitted: () => void }) {
  const [local, setLocal] = useState<Damage[]>(run.damages);
  const [touched, setTouched] = useState<Set<string>>(new Set());
  const [added, setAdded] = useState<NewDamage[]>([]);
  const [types, setTypes] = useState<{ id: string; label: string }[]>([]);
  const [newType, setNewType] = useState<string | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  // Fotoğrafa iki dokunuşla kutu çizme: hangi dosyada çiziliyor, ilk köşe, ortaya çıkan kutu
  const [drawFile, setDrawFile] = useState<string | null>(null);
  const [corner, setCorner] = useState<[number, number] | null>(null);
  const [draft, setDraft] = useState<BBox | null>(null);
  const onTap = (x: number, y: number) => {
    if (!corner || draft) { setCorner([x, y]); setDraft(null); return; }
    const b = boxFromCorners(corner, [x, y]);
    if (b) setDraft(b); else setCorner([x, y]);
  };
  const stopDraw = () => { setDrawFile(null); setCorner(null); setDraft(null); };
  
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => { api.damageTypes(run.building_profile?.typology).then(setTypes).catch(() => setTypes([])); }, [run.building_profile?.typology]);

  const update = (id: string, patch: Partial<Damage>) => {
    setLocal((ds) => ds.map((d) => (d.id === id ? { ...d, ...patch } : d)));
    setTouched((t) => new Set(t).add(id));
  };
  const byFile = useMemo(() => {
    const m = new Map<string, Damage[]>();
    // Hasar bulunmayan fotoğraflar da listelenir ki kullanıcı üzerine kutu çizebilsin
    for (const f of run.project.files) if (f.kind === 'damage_photo' || f.kind === 'facade_photo' || f.kind === 'detail_photo') m.set(f.id, []);
    for (const d of local) if (d.file_id) m.set(d.file_id, [...(m.get(d.file_id) ?? []), d]);
    return m;
  }, [local, run.project.files]);

  const submit = async () => {
    setBusy(true);
    setErr(null);
    const edits: DamageEdit[] = local.filter((d) => touched.has(d.id)).map((d) => {
      const orig = run.damages.find((o) => o.id === d.id)!;
      if (d.review.status === 'rejected') return { id: d.id, status: 'rejected' };
      return d.severity !== orig.severity ? { id: d.id, status: 'edited', severity: d.severity } : { id: d.id, status: 'accepted' };
    });
    try { await api.reviewDamages(run.run_id, edits, added); onSubmitted(); } catch (e) { setErr(String(e)); } finally { setBusy(false); }
  };

  let n = 0;
  return (
    <View>
      <Card>
        <H>Onay 1 — Hasar listesi</H>
        <P muted>Model {run.damages.length} hasar önerdi. Hatalıları reddedin, şiddeti düzeltin, eksik olanı ekleyin. Dokunmadıklarınız toplu kabul edilir.</P>
      </Card>
      {[...byFile.entries()].map(([fileId, ds]) => (
        <Card key={fileId}>
          <DamageOverlay source={api.fileSource(fileId)} damages={ds} selectedId={sel}
            extraBoxes={added.filter((a) => a.file_id === fileId && a.bbox).map((a) => a.bbox!)}
            onTap={drawFile === fileId ? onTap : undefined}
            draftCorner={drawFile === fileId && !draft ? corner : null} draftBox={drawFile === fileId ? draft : null} />
          <Text style={[s.act, { marginTop: 6 }]} onPress={() => (drawFile === fileId ? stopDraw() : (stopDraw(), setDrawFile(fileId)))}>
            {drawFile === fileId ? 'Çizimi iptal et' : '▢ Bu fotoğrafa eksik hasar kutusu çiz'}
          </Text>
          {drawFile === fileId && (
            <P muted>{!corner ? 'Kutunun bir köşesine dokunun.' : !draft ? 'Şimdi karşı köşeye dokunun.' : 'Kutu hazır. Aşağıdan hasar türünü seçip “Ekle”ye basın (yeniden dokunarak baştan çizebilirsiniz).'}</P>
          )}
          {ds.map((d) => {
            n += 1;
            const rejected = d.review.status === 'rejected';
            return (
              <Pressable key={d.id} onPress={() => setSel(d.id)} style={[s.row, rejected && { opacity: 0.45 }, sel === d.id && { backgroundColor: C.sand }]}>
                <View style={[s.sev, { backgroundColor: SEVERITY_COLORS[d.severity] }]}><Text style={s.sevText}>{n}</Text></View>
                <View style={{ flex: 1 }}>
                  <Text style={s.title}>{d.label}</Text>
                  <Text style={s.sub}>{d.location_text ?? '—'} • şiddet {d.severity}/4 • güven {Math.round(d.confidence * 100)}%</Text>
                  <View style={s.actions}>
                    <Text style={s.act} onPress={() => update(d.id, { severity: Math.max(1, d.severity - 1) })}>− şiddet</Text>
                    <Text style={s.act} onPress={() => update(d.id, { severity: Math.min(4, d.severity + 1) })}>+ şiddet</Text>
                    <Text style={[s.act, { color: rejected ? C.green : C.red }]} onPress={() => update(d.id, { review: { status: rejected ? 'accepted' : 'rejected' } })}>
                      {rejected ? 'Geri al' : 'Reddet'}
                    </Text>
                  </View>
                </View>
              </Pressable>
            );
          })}
        </Card>
      ))}
      <Card>
        <H>Eksik hasar ekle</H>
        <Chips value={newType} onChange={setNewType} options={types.map((t) => ({ value: t.id, label: t.label }))} />
        <P muted>{draft && drawFile ? 'Çizdiğiniz kutu bu hasara bağlanacak.' : byFile.size ? 'İsterseniz önce yukarıdaki fotoğrafa kutu çizin; çizmezseniz hasar kutusuz eklenir.' : 'Hasar kutusuz eklenir.'}</P>
        <Button title="Ekle" kind="secondary" disabled={!newType} onPress={() => {
          const box = draft && drawFile ? { file_id: drawFile, bbox: draft } : {};
          setAdded((a) => [...a, { damage_type: newType!, severity: 2, ...box }]);
          setNewType(null); stopDraw();
        }} />
        {added.map((a, i) => (
          <View key={i} style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
            <P>+ {types.find((t) => t.id === a.damage_type)?.label ?? a.damage_type} {a.bbox ? '(kutulu)' : '(kutusuz)'} — sizin eklediğiniz</P>
            <Text style={[s.act, { color: C.red }]} onPress={() => setAdded((xs) => xs.filter((_, j) => j !== i))}>Sil</Text>
          </View>
        ))}
      </Card>
      {err && <P>{err}</P>}
      <Button title="Hasar listesini onayla" onPress={submit} loading={busy} />
    </View>
  );
}

const s = StyleSheet.create({
  row: { flexDirection: 'row', paddingVertical: 8, borderBottomWidth: 1, borderColor: C.sand2, gap: 10 },
  sev: { width: 26, height: 26, borderRadius: 13, alignItems: 'center', justifyContent: 'center', marginTop: 2 },
  sevText: { color: '#fff', fontWeight: '700' },
  title: { color: C.stone, fontWeight: '600' },
  sub: { color: C.grey, fontSize: 12 },
  actions: { flexDirection: 'row', gap: 16, marginTop: 4 },
  act: { color: C.terra, fontWeight: '600', fontSize: 13 },
});
