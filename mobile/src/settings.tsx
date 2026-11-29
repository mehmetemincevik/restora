import { File, Paths } from 'expo-file-system';
import * as SecureStore from 'expo-secure-store';
import { createContext, ReactNode, useContext, useEffect, useState } from 'react';

/** API adresi (dosyada) ve oturum (token yalnızca güvenli depoda, düz dosyada değil). */
export interface Settings { apiUrl: string; user: string }
export interface SessionUser { id: string; email: string; name: string; role: 'admin' | 'mimar' | 'izleyici' }
export interface Session { token: string; user: SessionUser }

const DEFAULTS: Settings = { apiUrl: process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:3000', user: '' };
const file = () => new File(Paths.document, 'restora-settings.json');
const SESSION_KEY = 'restora.session';

let current: Settings = DEFAULTS;
let session: Session | null = null;
let onSession: (s: Session | null) => void = () => {};
export const getSettings = () => current;
export const getSession = () => session;

export function setSession(s: Session | null) {
  session = s;
  try {
    if (s) void SecureStore.setItemAsync(SESSION_KEY, JSON.stringify(s));
    else void SecureStore.deleteItemAsync(SESSION_KEY);
  } catch { /* güvenli depo yoksa bellekte kalır */ }
  onSession(s);
}

/** İstek başlıkları: oturum varsa Bearer; yoksa (AUTH_MODE=off sunucu) x-user. */
export function authHeaders(): Record<string, string> {
  if (session) return { Authorization: `Bearer ${session.token}` };
  return current.user ? { 'x-user': encodeURIComponent(current.user) } : {};
}

const Ctx = createContext<{ settings: Settings; save: (s: Settings) => void; session: Session | null; ready: boolean }>({ settings: DEFAULTS, save: () => {}, session: null, ready: false });

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<Settings>(DEFAULTS);
  const [sess, setSess] = useState<Session | null>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    onSession = setSess;
    try {
      const f = file();
      if (f.exists) {
        const loaded = { ...DEFAULTS, ...JSON.parse(f.textSync()) } as Settings;
        current = loaded;
        setSettings(loaded);
      }
    } catch { /* ilk açılış */ }
    SecureStore.getItemAsync(SESSION_KEY)
      .then((raw) => { if (raw) { session = JSON.parse(raw) as Session; setSess(session); } })
      .catch(() => undefined)
      .finally(() => setReady(true));
  }, []);
  const save = (s: Settings) => {
    current = s;
    setSettings(s);
    try {
      const f = file();
      if (!f.exists) f.create();
      f.write(JSON.stringify(s));
    } catch { /* kalıcı yazılamazsa bellekte kalır */ }
  };
  return <Ctx.Provider value={{ settings, save, session: sess, ready }}>{children}</Ctx.Provider>;
}

export const useSettings = () => useContext(Ctx);
