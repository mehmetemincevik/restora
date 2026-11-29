import { Directory, File, Paths } from 'expo-file-system';
import { router, useLocalSearchParams } from 'expo-router';
import * as Sharing from 'expo-sharing';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { api } from '../../api';
import { authHeaders } from '../../settings';
import { DamageReview } from '../../components/DamageReview';
import { ProgressSteps } from '../../components/ProgressSteps';
import { ScenarioPicker } from '../../components/ScenarioPicker';
import { Banner, Button, Card, H, P } from '../../components/ui';
import { subscribe } from '../../sse';
import { C, PRIORITY_TR } from '../../theme';
import type { RunEvent, RunResult } from '../../types';

export default function RunScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [run, setRun] = useState<RunResult | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [pdfBusy, setPdfBusy] = useState<'pdf' | 'pafta' | null>(null);
  const lastSeq = useRef(-1);

  const refresh = useCallback(async () => {
    try { setRun(await api.getRun(id)); setErr(null); } catch (e) { setErr(String(e)); }
  }, [id]);

  useEffect(() => {
    void refresh();
    let stop: (() => void) | null = null;
    let alive = true;
    const connect = () => {
      stop = subscribe(api.eventsUrl(id, lastSeq.current), (e) => {
        lastSeq.current = e.seq;
        setEvents((evs) => [...evs, e]);
        if (['paused', 'completed', 'failed', 'node_finished'].includes(e.type)) void refresh();
      }, () => {
        // akış bitti: çalışma sürüyorsa yeniden bağlan
        if (alive) setTimeout(() => { if (alive) connect(); }, 1500);
      });
    };
    connect();
    return () => { alive = false; stop?.(); };
  }, [id, refresh]);

  const openDoc = async (kind: 'pdf' | 'pafta') => {
    setPdfBusy(kind);
    try {
      // Expo Go'da önbellek alt klasörü hazır olmayabilir (ENOENT); önce klasörü oluştur, sonra üzerine yazarak indir
      const dir = new Directory(Paths.cache, 'restora');
      if (!dir.exists) dir.create({ intermediates: true, idempotent: true });
      const dest = new File(dir, `restora_${kind}_${id.slice(0, 8)}.pdf`);
      const file = await File.downloadFileAsync(kind === 'pdf' ? api.pdfUrl(id) : api.paftaUrl(id), dest, { idempotent: true, headers: authHeaders() });
      if (await File.canPreview(file)) await File.preview(file, { title: kind === 'pdf' ? 'RESTORA şablonu' : 'RESTORA müdahale paftası' });
      else await Sharing.shareAsync(file.uri, { mimeType: 'application/pdf' });
    } catch (e) {
      setErr(`${kind === 'pdf' ? 'PDF' : 'Pafta'} açılamadı: ${String(e)}`);
    } finally {
      setPdfBusy(null);
    }
  };

  if (!run) return <View style={{ padding: 14 }}>{err ? <Banner tone="red" text={err} /> : <P>Yükleniyor…</P>}</View>;
  const sp = run.structural_priority;
  return (
    <ScrollView contentContainerStyle={{ padding: 14 }}>
      {err && <Banner tone="red" text={err} />}
      {run._stale && <Banner text="Agent yeniden başlamış; son kaydedilen durum gösteriliyor." />}
      {run.status === 'failed' && <Banner tone="red" text={`Analiz başarısız: ${run.error ?? ''}`} />}

      <Card>
        <H>{run.project.name}</H>
        <ProgressSteps events={events} status={run.status} />
      </Card>

      {sp && (
        <Banner tone={sp.level === 'high' || sp.level === 'urgent' ? 'red' : 'amber'}
          text={`Yapısal değerlendirme önceliği: ${PRIORITY_TR[sp.level]}. ${sp.reasons.join('; ')}. ${sp.policy_note}`} />
      )}

      {run.building_profile && (
        <Card>
          <H>Yapı kimliği</H>
          <P>{run.building_profile.building_type} • {run.building_profile.period ?? 'dönem ?'} • {run.building_profile.style ?? ''}</P>
          <P muted>{run.building_profile.structural_system}</P>
          <P muted>Güven: {Math.round(run.building_profile.confidence * 100)}%</P>
        </Card>
      )}

      {run.site_context && (
        <Card>
          <H>Saha bağlamı</H>
          <P>Deprem (AFAD): {run.site_context.hazard.pga_dd2 ?? '—'} {run.site_context.hazard.note ? `• ${run.site_context.hazard.note}` : ''}</P>
          {run.site_context.hazard.reference?.pga != null && (
            <P muted>Bölgesel referans (resmî değil, {run.site_context.hazard.reference.model}): PGA ≈ {run.site_context.hazard.reference.pga} g (475 yıl, kaya)</P>
          )}
          <P>İklim: don günü {run.site_context.climate.frost_days_per_year ?? '—'}/yıl, don-çözülme {run.site_context.climate.freeze_thaw_cycles_per_year ?? '—'}/yıl, yağış {run.site_context.climate.annual_precip_mm ?? '—'} mm ({run.site_context.climate.source})</P>
          {run.site_context.notes.map((n, i) => <P key={i} muted>• {n}</P>)}
        </Card>
      )}

      {run.status === 'awaiting_damage_review' && <DamageReview run={run} onSubmitted={refresh} />}
      {run.status === 'awaiting_scenario_selection' && <ScenarioPicker run={run} onSubmitted={refresh} />}

      {run.status === 'completed' && run.template && (
        <Card>
          <H>Restorasyon şablonu — Senaryo {run.template.scenario_id}</H>
          {run.template.phases.map((ph) => <P key={ph.order}>Aşama {ph.order}: {ph.name} ({ph.steps.length} adım)</P>)}
          {run.template.new_needs.length > 0 && <P muted>Yeni işlev: {run.template.new_needs.map((n) => n.need).join(', ')}</P>}
          {run.template.feasibility && (() => {
            const f = run.template.feasibility;
            const fmt = (v: [number, number] | null, u: string) => (v ? `${v[0].toLocaleString('tr-TR')} – ${v[1].toLocaleString('tr-TR')} ${u}` : 'bant girilmemiş');
            return (
              <View style={{ marginTop: 6 }}>
                <P>Ön fizibilite: kapsam {{ dar: 'dar', orta: 'orta', genis: 'geniş' }[f.scope_class]} • {f.step_count} iş kalemi • {f.disciplines.length} disiplin</P>
                <P muted>Maliyet: {f.cost_try_total ? fmt(f.cost_try_total, 'TL') : fmt(f.cost_try_per_m2, 'TL/m²')} • Süre: {fmt(f.duration_months, 'ay')}</P>
              </View>
            );
          })()}
          {run.template.compliance.open_warnings.length > 0 && (
            <Text style={{ color: C.amber, marginTop: 6 }}>{run.template.compliance.open_warnings.length} açık uyarı PDF'te listelendi.</Text>
          )}
          <Button title="PDF'i aç / paylaş" onPress={() => openDoc('pdf')} loading={pdfBusy === 'pdf'} />
          {run.pafta_path ? <Button title="Müdahale paftasını aç (A3)" kind="secondary" onPress={() => openDoc('pafta')} loading={pdfBusy === 'pafta'} /> : null}
          {/* DXF analizden sonra da yüklenebilir; liste rölöve ekranında projeden güncel okunur */}
          <Button title="Hasarları ölçekli rölöveye işle" kind="secondary" onPress={() => router.push(`/rolove/${id}`)} />
          <P muted>{run.template.disclaimer}</P>
        </Card>
      )}
    </ScrollView>
  );
}
