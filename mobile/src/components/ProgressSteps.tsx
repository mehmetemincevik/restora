import { StyleSheet, Text, View } from 'react-native';
import { C } from '../theme';
import type { RunEvent } from '../types';

const STEPS: [string, string][] = [
  ['intake', 'Dosyalar'], ['building', 'Yapı analizi'], ['damage', 'Hasar tespiti'], ['context', 'Deprem ve iklim'],
  ['damage_review', 'Onay 1'], ['intervention', 'Senaryolar'], ['compliance', 'Eleştirmen'], ['scenario_selection', 'Onay 2'], ['template', 'PDF'],
];

/** Onay adımı kullanıcıyı beklerken grafik duraklar; o adım "sizi bekliyor" olarak gösterilir. */
const WAITING: Record<string, string> = { awaiting_damage_review: 'damage_review', awaiting_scenario_selection: 'scenario_selection' };

/** SSE olaylarından adım çubuğu. */
export function ProgressSteps({ events, status }: { events: RunEvent[]; status?: string }) {
  const waiting = status ? WAITING[status] : undefined;
  const done = new Set(events.filter((e) => e.type === 'node_finished').map((e) => e.node));
  const started = new Set(events.filter((e) => e.type === 'node_started').map((e) => e.node));
  const violations = events.filter((e) => e.type === 'violation');
  return (
    <View>
      {STEPS.map(([id, label]) => {
        const state = done.has(id) ? 'done' : id === waiting ? 'waiting' : started.has(id) ? 'active' : 'todo';
        return (
          <View key={id} style={s.row}>
            <View style={[s.dot, state === 'done' && { backgroundColor: C.green }, (state === 'active' || state === 'waiting') && { backgroundColor: C.amber }]} />
            <Text style={[s.text, state === 'todo' && { color: C.grey }, state === 'waiting' && { color: C.amber, fontWeight: '700' }]}>
              {label}{state === 'active' ? ' …' : state === 'waiting' ? ' — sizi bekliyor (aşağıda) ↓' : ''}
            </Text>
          </View>
        );
      })}
      {violations.length > 0 && (
        <View style={s.viol}>
          <Text style={{ fontWeight: '700', color: C.red, marginBottom: 4 }}>Eleştirmen yakaladı:</Text>
          {violations.slice(-4).map((v) => <Text key={v.seq} style={{ color: C.stone, fontSize: 13 }}>• {v.message}</Text>)}
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 4 },
  dot: { width: 12, height: 12, borderRadius: 6, backgroundColor: C.sand2, marginRight: 10 },
  text: { color: C.stone, fontSize: 14 },
  viol: { marginTop: 8, padding: 10, borderRadius: 8, backgroundColor: '#FDECEA' },
});
