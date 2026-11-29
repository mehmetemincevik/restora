import { useEffect, useState } from 'react';
import { GestureResponderEvent, Image, LayoutChangeEvent, Pressable, View } from 'react-native';
import Svg, { Circle, Polygon, Text as SvgText } from 'react-native-svg';

export type Pt = [number, number];
/** Nokta sırası her iki görselde aynı olmalı. */
export const CORNER_LABELS = ['sol-alt', 'sağ-alt', 'sağ-üst', 'sol-üst'] as const;

type Props = {
  source: { uri: string; headers?: Record<string, string> };
  points: Pt[];
  onChange: (pts: Pt[]) => void;
  color?: string;
};

/** Görsel üzerinde sırayla 4 nokta işaretleme (normalize 0–1, sol-üst orijin). Görselin gerçek en-boy oranı korunur. */
export function PointPicker({ source, points, onChange, color = '#1565C0' }: Props) {
  const [w, setW] = useState(0);
  const [aspect, setAspect] = useState(1.5);
  useEffect(() => {
    Image.getSizeWithHeaders(source.uri, source.headers ?? {}, (iw, ih) => { if (iw > 0 && ih > 0) setAspect(iw / ih); }, () => undefined);
  }, [source.uri]);
  const h = w / aspect;
  const onLayout = (e: LayoutChangeEvent) => setW(e.nativeEvent.layout.width);
  const tap = (e: GestureResponderEvent) => {
    if (w <= 0 || points.length >= 4) return;
    const { locationX, locationY } = e.nativeEvent;
    onChange([...points, [Math.min(1, Math.max(0, locationX / w)), Math.min(1, Math.max(0, locationY / h))]]);
  };
  return (
    <View onLayout={onLayout} style={{ width: '100%', height: h || 200, borderRadius: 10, overflow: 'hidden', backgroundColor: '#eee' }}>
      {w > 0 && (
        <Pressable onPress={tap} style={{ width: w, height: h }}>
          <Image source={source} style={{ width: w, height: h }} resizeMode="contain" />
          <Svg width={w} height={h} style={{ position: 'absolute', left: 0, top: 0 }} pointerEvents="none">
            {points.length === 4 && (
              <Polygon points={points.map(([x, y]) => `${x * w},${y * h}`).join(' ')} stroke={color} strokeWidth={2} fill={color} fillOpacity={0.12} />
            )}
            {points.map(([x, y], i) => (
              <Circle key={i} cx={x * w} cy={y * h} r={9} fill={color} stroke="#fff" strokeWidth={2} />
            ))}
            {points.map(([x, y], i) => (
              <SvgText key={`t${i}`} x={x * w} y={y * h + 4} fill="#fff" fontSize={11} fontWeight="bold" textAnchor="middle">{`${i + 1}`}</SvgText>
            ))}
          </Svg>
        </Pressable>
      )}
    </View>
  );
}

/** Dört nokta dışbükey ve tek yönde sıralı mı? (Agent da 422 ile kontrol eder; burada erken uyarı.) */
export function isValidQuad(p: Pt[]): boolean {
  if (p.length !== 4) return false;
  let sign = 0;
  for (let i = 0; i < 4; i++) {
    const [ax, ay] = p[i], [bx, by] = p[(i + 1) % 4], [cx, cy] = p[(i + 2) % 4];
    const z = (bx - ax) * (cy - by) - (by - ay) * (cx - bx);
    if (Math.abs(z) < 1e-6) return false;
    const s = Math.sign(z);
    if (sign && s !== sign) return false;
    sign = s;
  }
  return true;
}
