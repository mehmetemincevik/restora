import { Controller, Get, Query } from '@nestjs/common';
import { Public } from '../auth/auth.decorators';
import { config } from '../config';
import { AgentClient } from '../agent/agent.client';

@Controller()
export class KnowledgeController {
  constructor(private readonly agent: AgentClient) {}

  @Public()
  @Get('health')
  async health() {
    let agent: unknown = null;
    try { agent = await this.agent.request('GET', '/health'); } catch (e) { agent = { ok: false, error: String(e) }; }
    return { ok: true, auth: config.authMode, agent };
  }

  @Get('knowledge/damage-types')
  damageTypes(@Query('typology') typology?: string) {
    return this.agent.request('GET', `/knowledge/damage-types${typology ? `?typology=${encodeURIComponent(typology)}` : ''}`);
  }
}
