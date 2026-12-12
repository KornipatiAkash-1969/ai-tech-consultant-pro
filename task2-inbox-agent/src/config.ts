import path from 'node:path';
import dotenv from 'dotenv';

const projectRoot = path.resolve(__dirname, '..', '..');
dotenv.config({ path: path.join(projectRoot, '.env') });
dotenv.config({ path: path.resolve(__dirname, '..', '.env') });

export const config = {
  host: (process.env.HOST || '127.0.0.1').trim(),
  port: Number(process.env.PORT || process.env.TASK2_PORT || 8002),
  task1BaseUrl: (process.env.TASK1_BASE_URL || 'http://127.0.0.1:8001').replace(/\/+$/, ''),
  kbApiToken: process.env.KB_API_TOKEN || 'dev-internal-token',
  anthropicApiKey: (process.env.ANTHROPIC_API_KEY || '').trim(),
  claudePrimaryModel: process.env.CLAUDE_PRIMARY_MODEL || 'claude-sonnet-4-20250514',
  claudeFastModel: process.env.CLAUDE_FAST_MODEL || 'claude-3-5-haiku-20241022',
  geminiApiKey: (process.env.GEMINI_API_KEY || '').trim(),
  geminiModel: (process.env.GEMINI_MODEL || 'gemini-3.5-flash-lite').trim(),
  dbPath:
    process.env.INBOX_DB_PATH ||
    (process.env.VERCEL
      ? '/tmp/inbox_agent.db'
      : path.resolve(__dirname, '..', 'data', 'inbox_agent.db')),
  autonomyThreshold: Number(process.env.INBOX_AUTONOMY_THRESHOLD || 20),
  get hasAnthropicKey(): boolean {
    return Boolean(this.anthropicApiKey);
  },
  get hasGeminiKey(): boolean {
    return Boolean(this.geminiApiKey);
  },
  get activeLlmMode(): 'anthropic' | 'gemini_fallback' | 'local_fallback' {
    if (this.hasAnthropicKey) return 'anthropic';
    if (this.hasGeminiKey) return 'gemini_fallback';
    return 'local_fallback';
  },
};
