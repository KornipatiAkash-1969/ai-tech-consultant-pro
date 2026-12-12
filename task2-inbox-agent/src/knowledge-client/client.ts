import { config } from '../config';
import { KnowledgeQueryResponse, validateKnowledgeResponse } from '../validation/schema';

export type { KnowledgeQueryResponse };

export interface KnowledgeClientResult {
  ok: boolean;
  data?: KnowledgeQueryResponse;
  error?: string;
}

export class KnowledgeClient {
  private readonly baseUrl: string;
  private readonly apiToken: string;

  constructor(baseUrl?: string, apiToken?: string) {
    this.baseUrl = (baseUrl || config.task1BaseUrl).replace(/\/+$/, '');
    this.apiToken = apiToken || config.kbApiToken;
  }

  async checkHealth(): Promise<{ reachable: boolean; detail?: Record<string, unknown>; error?: string }> {
    try {
      const resp = await fetch(`${this.baseUrl}/health`, {
        signal: AbortSignal.timeout(4000),
      });
      if (!resp.ok) {
        return { reachable: false, error: `HTTP ${resp.status}` };
      }
      const json = (await resp.json()) as Record<string, unknown>;
      return { reachable: true, detail: json };
    } catch (err) {
      return { reachable: false, error: err instanceof Error ? err.message : String(err) };
    }
  }

  async query(question: string, context?: Record<string, unknown>, model?: string): Promise<KnowledgeClientResult> {
    try {
      const resp = await fetch(`${this.baseUrl}/query`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(this.apiToken ? { Authorization: `Bearer ${this.apiToken}` } : {}),
        },
        body: JSON.stringify({
          question,
          top_k: 5,
          model: model || undefined,
          auto_escalate: true,
          context: context || {},
        }),
        signal: AbortSignal.timeout(12000),
      });
      if (!resp.ok) {
        return { ok: false, error: `Knowledge Brain API error (HTTP ${resp.status})` };
      }
      const raw = await resp.json();
      const parsed = validateKnowledgeResponse(raw);
      if (!parsed.success) {
        return { ok: false, error: `Invalid Knowledge Brain response contract: ${parsed.error}` };
      }
      return { ok: true, data: parsed.data };
    } catch (err) {
      return {
        ok: false,
        error: `Knowledge Brain unreachable: ${err instanceof Error ? err.message : String(err)}`,
      };
    }
  }
}
