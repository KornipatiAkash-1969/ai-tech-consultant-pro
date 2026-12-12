const metaEnv = (import.meta as unknown as { env?: Record<string, string | undefined> & { PROD?: boolean } }).env || {};
const isProd = Boolean(metaEnv.PROD);

export const TASK1_URL = (metaEnv.VITE_TASK1_URL || (isProd ? '/api/kb' : 'http://127.0.0.1:8001')).replace(/\/+$/, '');
export const TASK2_URL = (metaEnv.VITE_TASK2_URL || (isProd ? '/api/inbox' : 'http://127.0.0.1:8002')).replace(/\/+$/, '');
export const TASK3_URL = (metaEnv.VITE_TASK3_URL || (isProd ? '/api/scope' : 'http://127.0.0.1:8003')).replace(/\/+$/, '');

export async function apiFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
  });
  const text = await res.text();
  let json: unknown = {};
  try {
    json = text ? JSON.parse(text) : {};
  } catch {
    json = { detail: text };
  }
  if (!res.ok) {
    const errObj = json as { detail?: string; error?: string };
    throw new Error(errObj.detail || errObj.error || `HTTP ${res.status}`);
  }
  return json as T;
}

export interface ServiceHealth {
  task1: { ok: boolean; data?: Record<string, unknown>; error?: string };
  task2: { ok: boolean; data?: Record<string, unknown>; error?: string };
  task3: { ok: boolean; data?: Record<string, unknown>; error?: string };
}

export async function fetchAllServiceHealth(): Promise<ServiceHealth> {
  const probe = async (url: string) => {
    try {
      const data = await apiFetch<Record<string, unknown>>(`${url}/health`, {
        signal: AbortSignal.timeout(3500),
      });
      return { ok: true, data };
    } catch (err) {
      return { ok: false, error: err instanceof Error ? err.message : 'Offline' };
    }
  };
  const [task1, task2, task3] = await Promise.all([
    probe(TASK1_URL),
    probe(TASK2_URL),
    probe(TASK3_URL),
  ]);
  return { task1, task2, task3 };
}
