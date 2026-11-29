import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, TextInputProps, View, ViewStyle } from 'react-native';
import { C } from '../theme';

export function Button({ title, onPress, kind = 'primary', disabled, loading }: {
  title: string; onPress: () => void; kind?: 'primary' | 'secondary' | 'danger'; disabled?: boolean; loading?: boolean;
}) {
  const bg = kind === 'primary' ? C.terra : kind === 'danger' ? C.red : C.white;
  const fg = kind === 'secondary' ? C.stone : C.white;
  return (
    <Pressable accessibilityRole="button" onPress={onPress} disabled={disabled || loading}
      style={({ pressed }) => [s.btn, { backgroundColor: bg, opacity: disabled ? 0.4 : pressed ? 0.8 : 1 }, kind === 'secondary' && s.btnSec]}>
      {loading ? <ActivityIndicator color={fg} /> : <Text style={[s.btnText, { color: fg }]}>{title}</Text>}
    </Pressable>
  );
}

export const Card = ({ children, style }: { children: React.ReactNode; style?: ViewStyle }) => <View style={[s.card, style]}>{children}</View>;
export const H = ({ children }: { children: React.ReactNode }) => <Text style={s.h}>{children}</Text>;
export const P = ({ children, muted }: { children: React.ReactNode; muted?: boolean }) => <Text style={[s.p, muted && { color: C.grey }]}>{children}</Text>;

export function Field({ label, ...props }: TextInputProps & { label: string }) {
  return (
    <View style={{ marginBottom: 10 }}>
      <Text style={s.label}>{label}</Text>
      <TextInput placeholderTextColor={C.grey} style={s.input} {...props} />
    </View>
  );
}

export function Chips<T extends string>({ options, value, onChange }: { options: { value: T; label: string }[]; value: T | null; onChange: (v: T) => void }) {
  return (
    <View style={s.chips}>
      {options.map((o) => (
        <Pressable key={o.value} onPress={() => onChange(o.value)} style={[s.chip, value === o.value && s.chipOn]}>
          <Text style={[s.chipText, value === o.value && { color: C.white }]}>{o.label}</Text>
        </Pressable>
      ))}
    </View>
  );
}

export const Banner = ({ text, tone = 'amber' }: { text: string; tone?: 'amber' | 'red' | 'green' }) => {
  const map = { amber: [C.amberL, C.amber], red: ['#FDECEA', C.red], green: [C.greenL, C.green] } as const;
  return <View style={[s.banner, { backgroundColor: map[tone][0], borderColor: map[tone][1] }]}><Text style={{ color: C.stone }}>{text}</Text></View>;
};

const s = StyleSheet.create({
  btn: { paddingVertical: 13, paddingHorizontal: 16, borderRadius: 10, alignItems: 'center', marginVertical: 4 },
  btnSec: { borderWidth: 1, borderColor: C.sand2 },
  btnText: { fontWeight: '700', fontSize: 15 },
  card: { backgroundColor: C.white, borderRadius: 12, padding: 14, marginBottom: 12, borderWidth: 1, borderColor: C.sand2 },
  h: { fontSize: 17, fontWeight: '700', color: C.stone, marginBottom: 6 },
  p: { fontSize: 14, color: C.stone, lineHeight: 20 },
  label: { fontSize: 13, color: C.grey, marginBottom: 4 },
  input: { borderWidth: 1, borderColor: C.sand2, borderRadius: 8, padding: 10, fontSize: 15, color: C.stone, backgroundColor: C.white },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 10 },
  chip: { paddingVertical: 7, paddingHorizontal: 12, borderRadius: 16, borderWidth: 1, borderColor: C.sand2, backgroundColor: C.white },
  chipOn: { backgroundColor: C.terra, borderColor: C.terra },
  chipText: { color: C.stone, fontSize: 13 },
  banner: { borderWidth: 1, borderRadius: 10, padding: 10, marginBottom: 12 },
});
