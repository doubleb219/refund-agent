// Typed client for the customer storefront. Base URL from VITE_API_BASE
// (see .env.example), defaulting to the local backend.
//
// After login we hold a bearer token (persisted in localStorage) and send it as
// `Authorization: Bearer <token>` on every authenticated call. The server
// derives the customer identity from the token — it is never sent in a body.
import type {
  ChatMessageOut,
  ChatRequest,
  ChatResponse,
  Customer,
  LoginResponse,
  Order,
} from '../types';

const BASE: string =
  (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') ??
  'http://localhost:8000';

const TOKEN_KEY = 'refund_customer_token';

export class UnauthorizedError extends Error {}

let token: string | null = readToken();

function readToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(value: string): void {
  token = value;
  try {
    localStorage.setItem(TOKEN_KEY, value);
  } catch {
    /* keep in-memory copy */
  }
}

export function clearToken(): void {
  token = null;
  try {
    localStorage.removeItem(TOKEN_KEY);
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
    throw new UnauthorizedError('Session expired — please sign in again.');
  }
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText);
    throw new Error(`API ${res.status} ${res.statusText}: ${detail}`);
  }
  if (res.status === 204) return undefined as T; // no content (e.g. DELETE)
  return (await res.json()) as T;
}

export const api = {
  login: (email: string, password: string) =>
    http<LoginResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  me: () => http<Customer>('/me', undefined, { auth: true }),
  myOrders: () => http<Order[]>('/my/orders', undefined, { auth: true }),
  chat: (body: ChatRequest) =>
    http<ChatResponse>('/chat', { method: 'POST', body: JSON.stringify(body) }, { auth: true }),
  getChat: () => http<ChatMessageOut[]>('/my/chat', undefined, { auth: true }),
  clearChat: () => http<void>('/my/chat', { method: 'DELETE' }, { auth: true }),
};
