import * as Location from 'expo-location';
import { router } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Switch, Text, View } from 'react-native';
import { api } from '../api';
import { Banner, Button, Card, Chips, Field, H } from '../components/ui';
import { C } from '../theme';
import type { Typology } from '../types';

export default function NewProject() {
  const [name, setName] = useState('');
  const [lat, setLat] = useState('');
  const [lon, setLon] = useState('');
  const [label, setLabel] = useState('');
  const [group, setGroup] = useState<string | null>(null);
  const [sit, setSit] = useState('');
  const [currentUse, setCurrentUse] = useState('');
  const [targetUse, setTargetUse] = useState('');
  const [typology, setTypology] = useState<Typology | null>(null);
  const [coastal, setCoastal] = useState(false);
  const [area, setArea] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const locate = async () => {
    setErr(null);
    const { status } = await Location.requestForegroundPermissionsAsync();
    if (status !== 'granted') return setErr('Konum izni verilmedi; koordinatları elle girin.');
    const pos = await Location.getCurrentPositionAsync({});
    setLat(pos.coords.latitude.toFixed(6));
    setLon(pos.coords.longitude.toFixed(6));
  };

  const submit = async () => {
    const la = Number(lat.replace(',', '.'));
    const lo = Number(lon.replace(',', '.'));
    if (!name.trim() || Number.isNaN(la) || Number.isNaN(lo) || !lat || !lon) return setErr('Ad ve konum zorunlu.');
    setBusy(true);
    try {
      const p = await api.createProject({
        name: name.trim(), lat: la, lon: lo, locationLabel: label || null, registrationGroup: group, sit: sit || null,
        currentUse: currentUse || null, targetUse: targetUse || null, typologyHint: typology, coastal,
        floorAreaM2: area && Number(area.replace(',', '.')) > 0 ? Number(area.replace(',', '.')) : null,
      });
      router.replace({ pathname: '/project/[id]', params: { id: p.id } });
    } catch (e) {
      setErr(String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={{ padding: 14 }}>
      {err && <Banner tone="red" text={err} />}
      <Card>
        <H>Yapı</H>
        <Field label="Yapı adı" value={name} onChangeText={setName} placeholder="ör. Kalcılar Hanı" />
        <Text style={{ color: C.grey, marginBottom: 4 }}>Yapı tipi</Text>
        <Chips<Typology> value={typology} onChange={setTypology} options={[{ value: 'kagir_anitsal', label: 'Kagir anıtsal' }, { value: 'ahsap_sivil', label: 'Ahşap/karma sivil' }]} />
      </Card>
      <Card>
        <H>Konum</H>
        <Button title="Bulunduğum konumu al" kind="secondary" onPress={locate} />
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <View style={{ flex: 1 }}><Field label="Enlem" value={lat} onChangeText={setLat} keyboardType="numeric" /></View>
          <View style={{ flex: 1 }}><Field label="Boylam" value={lon} onChangeText={setLon} keyboardType="numeric" /></View>
        </View>
        <Field label="Konum adı" value={label} onChangeText={setLabel} placeholder="ör. İstanbul / Fatih" />
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
          <Text style={{ color: C.stone }}>Kıyıya yakın (tuz etkisi)</Text>
          <Switch value={coastal} onValueChange={setCoastal} />
        </View>
      </Card>
      <Card>
        <H>Tescil ve işlev</H>
        <Text style={{ color: C.grey, marginBottom: 4 }}>Koruma grubu (kurul kararından)</Text>
        <Chips value={group} onChange={setGroup} options={[{ value: 'I', label: 'I. grup' }, { value: 'II', label: 'II. grup' }, { value: 'belirsiz', label: 'Bilinmiyor' }]} />
        <Field label="Sit durumu" value={sit} onChangeText={setSit} placeholder="ör. kentsel sit" />
        <Field label="Mevcut işlev" value={currentUse} onChangeText={setCurrentUse} placeholder="ör. boş" />
        <Field label="Hedef işlev" value={targetUse} onChangeText={setTargetUse} placeholder="ör. butik otel" />
        <Field label="Toplam alan (m², opsiyonel — ön fizibilite bandı için)" value={area} onChangeText={setArea} keyboardType="numeric" placeholder="ör. 420" />
      </Card>
      <Button title="Projeyi oluştur" onPress={submit} loading={busy} />
    </ScrollView>
  );
}
