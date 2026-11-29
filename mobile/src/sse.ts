import { fetch as expoFetch } from 'expo/fetch';
import { authHeaders } from './settings';
import type { RunEvent } from './types';

/**
 * SSE okuyucu (taslakta "SSE canlı ilerleme" vurgusu). expo/fetch akışı destekler.
 * Bağlantı koparsa çağıran taraf son seq ile yeniden bağlanır.
 */
export function subscribe(url: string, onEvent: (e: RunEvent) => void, onEnd: () => void): () => void {
  const ctrl = new AbortController();
  (async () => {
    try {
      const res = await expoFetch(url, { headers: { Accept: 'text/event-stream', ...authHeaders() }, signal: ctrl.signal });
      if (!res.body) return onEnd();
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = '';
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let i: number;
        while ((i = buf.indexOf('\n\n')) >= 0) {
          const chunk = buf.slice(0, i);
          buf = buf.slice(i + 2);
          const data = chunk.split('\n').filter((l) => l.startsWith('data: ')).map((l) => l.slice(6)).join('\n');
          if (data) {
            try { onEvent(JSON.parse(data) as RunEvent); } catch { /* bozuk parça */ }
          }
        }
      }
    } catch { /* iptal veya ağ hatası */ }
    onEnd();
  })();
  return () => ctrl.abort();
}
