import { HttpException, Injectable, Logger } from '@nestjs/common';
import { config } from '../config';

/** Agent paylaşılan anahtarı (AGENT_TOKEN). */
const agentAuth = (): Record<string, string> => (config.agentToken ? { 'x-agent-token': config.agentToken } : {});

/** Python agent servisine HTTP istemcisi. Testlerde sahte sınıfla değiştirilir. */
@Injectable()
export class AgentClient {
  private readonly log = new Logger(AgentClient.name);

  async request<T>(method: string, path: string, body?: unknown): Promise<T> {
    let res: Response;
    try {
      res = await fetch(`${config.agentUrl}${path}`, {
        method,
        headers: { ...(body ? { 'content-type': 'application/json' } : {}), ...agentAuth() },
        body: body ? JSON.stringify(body) : undefined,
      });
    } catch (e) {
      this.log.error(`agent erişilemedi: ${e}`);
      throw new HttpException('Agent servisine ulaşılamadı', 502);
    }
    if (!res.ok) {
      const text = await res.text();
      let detail: unknown = text;
      try { detail = JSON.parse(text).detail ?? text; } catch { /* düz metin */ }
      throw new HttpException(typeof detail === 'string' ? detail : JSON.stringify(detail), res.status);
    }
    return (await res.json()) as T;
  }

  /** Akış (SSE, PDF, PNG) için ham yanıt. */
  async raw(path: string): Promise<Response> {
    try {
      return await fetch(`${config.agentUrl}${path}`, { headers: agentAuth() });
    } catch {
      throw new HttpException('Agent servisine ulaşılamadı', 502);
    }
  }
}
