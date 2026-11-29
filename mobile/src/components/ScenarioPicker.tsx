import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { api } from '../api';
import { C } from '../theme';
import type { RunResult, ScenarioId } from '../types';
import { Button, Card, Field, H, P } from './ui';

/** Onay 2: senaryo kartları, eleştirmen kararları, seçim. */
export function ScenarioPicker({ run, onSubmitted }: { run: RunResult; onSubmitted: () => void }) {
  const [sel, setSel] = useState<ScenarioId | null>(null);
  const [open, setOpen] = useState<ScenarioId | null>(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const submit = async () => {
    if (!sel) return;
    setBusy(true);
    try { await api.selectScenario(run.run_id, sel, note || undefined); onSubmitted(); } catch (e) { setErr(String(e)); } finally { setBusy(false); }
  };

  return (
    <View>
      <Card>
        <H>Onay 2 — Senaryo seçimi</H>
        <P muted>Eleştirmen {run.critic_rounds} tur çalıştı. Reddedilen model önerileri kartlarda görünür.</P>
      </Card>
      {run.scenarios.map((sc) => {
        const rejected = sc.suggestions.filter((x) => !x.accepted);
        const warnings = sc.violations.filter((v) => v.severity === 'warning');
        const errors = sc.violations.filter((v) => v.severity === 'error');
        return (
          <Pressable key={sc.id} onPress={() => setSel(sc.id)}>
            <Card style={sel === sc.id ? { borderColor: C.green, borderWidth: 2 } : undefined}>
              <Text style={s.title}>{sc.id} — {sc.label}</Text>
              <P>{sc.summary ?? ''}</P>
              <View style={s.meta}>
                <Text style={s.badge}>{sc.steps.length} adım</Text>
                <Text style={s.badge}>İlke skoru {sc.principle_score.toFixed(2)}</Text>
                {sc.steps.some((x) => x.needs_kurul) && <Text style={s.badge}>Kurul gerekli</Text>}
                {sc.steps.some((x) => x.needs_engineer) && <Text style={s.badge}>Mühendis gerekli</Text>}
              </View>
              {errors.map((v, i) => <Text key={`e${i}`} style={{ color: C.red }}>✕ {v.title ? `${v.title}: ` : ''}{v.message}</Text>)}
              {warnings.map((v, i) => <Text key={`w${i}`} style={{ color: C.amber, fontSize: 13 }}>! {v.title ? `${v.title}: ` : ''}{v.message}</Text>)}
              {rejected.map((x, i) => <Text key={`r${i}`} style={{ color: C.red, fontSize: 13 }}>Eleştirmen reddetti: "{x.material_text ?? x.text}" — {x.reason}</Text>)}
              <Text style={{ color: C.terra, marginTop: 6 }} onPress={() => setOpen(open === sc.id ? null : sc.id)}>{open === sc.id ? 'Adımları gizle' : 'Adımları göster'}</Text>
              {open === sc.id && sc.steps.map((st) => (
                <View key={st.id} style={s.step}>
                  <Text style={{ fontWeight: '600', color: C.stone }}>{st.id} {st.action}</Text>
                  {st.materials.length > 0 && <Text style={s.small}>Malzeme: {st.materials.map((m) => m.name).join('; ')}</Text>}
                  <Text style={s.small}>Kaynak: {st.sources.join(', ') || 'kaynak bulunamadı'}</Text>
                </View>
              ))}
            </Card>
          </Pressable>
        );
      })}
      <Field label="Seçim notu (iz kaydına yazılır)" value={note} onChangeText={setNote} placeholder="ör. yatırımcı otel işlevi istiyor" />
      {err && <P>{err}</P>}
      <Button title={sel ? `Senaryo ${sel}'yi onayla` : 'Bir senaryo seçin'} onPress={submit} disabled={!sel} loading={busy} />
    </View>
  );
}

const s = StyleSheet.create({
  title: { fontSize: 16, fontWeight: '700', color: C.stone, marginBottom: 4 },
  meta: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginVertical: 6 },
  badge: { backgroundColor: C.sand, color: C.stone, paddingHorizontal: 8, paddingVertical: 3, borderRadius: 10, fontSize: 12, overflow: 'hidden' },
  step: { borderTopWidth: 1, borderColor: C.sand2, paddingVertical: 6 },
  small: { color: C.grey, fontSize: 12 },
});
