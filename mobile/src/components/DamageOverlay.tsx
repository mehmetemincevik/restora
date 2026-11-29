import { useEffect, useState } from 'react';
import { GestureResponderEvent, Image, LayoutChangeEvent, Pressable, View } from 'react-native';
import Svg, { Circle, G, Rect, Text as SvgText } from 'react-native-svg';
import { SEVERITY_COLORS } from '../theme';
import type { BBox, Damage } from '../types';

type Props = {
  source: { uri: string; headers?: Record<string, string> };
  damages: Damage[];
  selectedId?: string | null;
  /** Kullanıcının eklediği, henüz gönderilmemiş kutular (kesikli çizilir). */
  extraBoxes?: BBox[];
  /** Çizim modu: verilirse fotoğrafa dokunuşlar normalize (x, y) olarak bildirilir. */
  onTap?: (x: number, y: number) => void;
  /** Çizim sırasında ilk köşe ve taslak kutu. */
  draftCorner?: [number, number] | null;
  draftBox?: BBox | null;
};

/**
 * Fotoğraf üzerinde hasar kutuları. bbox normalize [x,y,w,h]; fotoğrafın gerçek en-boy oranına göre çizilir.
 */
export function DamageOverlay({ source, damages, selectedId, extraBoxes = [], onTap, draftCorner, draftBox }: Props) {
  const [w, setW] = useState(0);
  const [aspect, setAspect] = useState(1.5);
  useEffect(() => {
    Image.getSizeWithHeaders(source.uri, source.headers ?? {}, (iw, ih) => { if (iw > 0 && ih > 0) setAspect(iw / ih); }, () => undefined);
  }, [source.uri]);
  const h = w / aspect;
  const onLayout = (e: LayoutChangeEvent) => setW(e.nativeEvent.layout.width);
  const tap = (e: GestureResponderEvent) => {
    if (!onTap || w <= 0) return;
    const { locationX, locationY } = e.nativeEvent;
    onTap(Math.min(1, Math.max(0, locationX / w)), Math.min(1, Math.max(0, locationY / h)));
  };
  return (
    <View onLayout={onLayout} style={{ width: '100%', height: h || 200, borderRadius: 10, overflow: 'hidden', backgroundColor: '#ddd' }}>
      {w > 0 && (
        <Pressable onPress={tap} disabled={!onTap} style={{ width: w, height: h }}>
          <Image source={source} style={{ width: w, height: h }} resizeMode="contain" />
          <Svg width={w} height={h} style={{ position: 'absolute', left: 0, top: 0 }} pointerEvents="none">
            {damages.map((d, i) => {
              if (!d.bbox || d.review.status === 'rejected') return null;
              const [x, y, bw, bh] = d.bbox;
              const color = SEVERITY_COLORS[d.severity] ?? '#E65100';
              const sel = d.id === selectedId;
              return (
                <G key={d.id}>
                  <Rect x={x * w} y={y * h} width={bw * w} height={bh * h} stroke={color} strokeWidth={sel ? 4 : 2} fill={color} fillOpacity={sel ? 0.25 : 0.12} />
                  <SvgText x={x * w + 4} y={y * h + 14} fill="#fff" stroke={color} strokeWidth={0.6} fontSize={13} fontWeight="bold">{`${i + 1}`}</SvgText>
                </G>
              );
            })}
            {extraBoxes.map(([x, y, bw, bh], i) => (
              <Rect key={`x${i}`} x={x * w} y={y * h} width={bw * w} height={bh * h} stroke="#1565C0" strokeWidth={2} strokeDasharray="6,4" fill="#1565C0" fillOpacity={0.1} />
            ))}
            {draftBox && (
              <Rect x={draftBox[0] * w} y={draftBox[1] * h} width={draftBox[2] * w} height={draftBox[3] * h} stroke="#1565C0" strokeWidth={3} fill="#1565C0" fillOpacity={0.2} />
            )}
            {draftCorner && <Circle cx={draftCorner[0] * w} cy={draftCorner[1] * h} r={6} fill="#1565C0" />}
          </Svg>
        </Pressable>
      )}
    </View>
  );
}

/** İki köşeden normalize bbox. Çok küçük kutular (yanlışlıkla çift dokunuş) null döner. */
export function boxFromCorners(a: [number, number], b: [number, number]): BBox | null {
  const x = Math.min(a[0], b[0]);
  const y = Math.min(a[1], b[1]);
  const bw = Math.abs(a[0] - b[0]);
  const bh = Math.abs(a[1] - b[1]);
  if (bw < 0.02 || bh < 0.02) return null;
  return [x, y, bw, bh];
}
