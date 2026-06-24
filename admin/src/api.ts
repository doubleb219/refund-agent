// Admin API client. Authenticates via username/password to obtain a bearer
// token (role=admin), which is sent as `Authorization: Bearer <token>` on every
// dashboard call. The server verifies the token's admin role on each request.
import type {
  Escalation,
  Policy,
  PolicyRuleIn,
  PolicyUpdate,
  ResolveResponse,
  TraceDetail,
  TraceSearchResponse,
  TraceSummary,
} from './types';

const BASE: string =
  (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') ??
  'http://localhost:8000';

const TOKEN_KEY = 'refund_admin_token';

export class UnauthorizedError extends Error {}

let token: string | null = readToken();

function readToken(): string | null {
  try {
    return sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(value: string): void {
  token = value;
  try {
    sessionStorage.setItem(TOKEN_KEY, value);
  } catch {
    /* keep in-memory copy */
  }
}

export function clearToken(): void {
  token = null;
  try {
    sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    /* ignore */
  }
}

export function hasToken(): boolean {
  return Boolean(token);
}

async function http<T>(path: string, init?: RequestInit, opts?: { auth?: boolean }): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((init?.headers as Record<string, string>) ?? {}),
  };
  if (opts?.auth && token) headers['Authorization'] = `Bearer ${token}`;

  const res = await fetch(`${BASE}${path}`, { ...init, headers });
  if (res.status === 401) {
    throw new UnauthorizedError('Admin authentication required or token invalid.');
  }
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText);
    throw new Error(`API ${res.status} ${res.statusText}: ${detail}`);
  }
  return (await res.json()) as T;
}

export const api = {
  login: (username: string, password: string) =>
    http<{ token: string }>('/auth/admin/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  getTraces: () => http<TraceSummary[]>('/traces', undefined, { auth: true }),
  searchTraces: (query: string) =>
    http<TraceSearchResponse>('/traces/search', { method: 'POST', body: JSON.stringify({ query }) }, { auth: true }),
  getTrace: (traceId: string) => http<TraceDetail>(`/traces/${traceId}`, undefined, { auth: true }),
  getPolicy: () => http<Policy>('/policy', undefined, { auth: true }),
  updatePolicy: (body: PolicyUpdate) =>
    http<Policy>('/policy', { method: 'PUT', body: JSON.stringify(body) }, { auth: true }),
  addPolicyRule: (body: PolicyRuleIn) =>
    http<Policy>('/policy/rules', { method: 'POST', body: JSON.stringify(body) }, { auth: true }),
  updatePolicyRule: (id: number, body: PolicyRuleIn) =>
    http<Policy>(`/policy/rules/${id}`, { method: 'PUT', body: JSON.stringify(body) }, { auth: true }),
  deletePolicyRule: (id: number) =>
    http<Policy>(`/policy/rules/${id}`, { method: 'DELETE' }, { auth: true }),
  updatePolicyDocument: (content: string) =>
    http<Policy>('/policy/document', { method: 'PUT', body: JSON.stringify({ content }) }, { auth: true }),
  getEscalations: () => http<Escalation[]>('/admin/escalations', undefined, { auth: true }),
  resolveEscalation: (orderId: number, action: 'approve' | 'deny', note?: string) =>
    http<ResolveResponse>(
      `/admin/escalations/${orderId}/resolve`,
      { method: 'POST', body: JSON.stringify({ action, note: note ?? null }) },
      { auth: true },
    ),
};
