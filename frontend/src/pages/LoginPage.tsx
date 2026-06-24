// Customer sign-in. Credentials are verified by the backend; on success we store
// the bearer token and hand the customer object up to the app shell.
import { useState } from 'react';
import { api, setToken, UnauthorizedError } from '../services/api';
import type { Customer } from '../types';

export default function LoginPage({ onSuccess }: { onSuccess: (c: Customer) => void }) {
  const [email, setEmail] = useState('liam.chen@outlook.com');
  const [password, setPassword] = useState('demo1234');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const res = await api.login(email.trim(), password);
      setToken(res.token);
      onSuccess(res.customer);
    } catch (e) {
      setErr(
        e instanceof UnauthorizedError || e instanceof Error
          ? 'Invalid email or password.'
          : 'Sign-in failed.',
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-6">
      <div className="w-full max-w-sm">
        <div className="mb-6 text-center">
          <div className="text-2xl font-bold text-slate-800">
            Shop<span className="text-amber-500">Smart</span>
          </div>
          <p className="mt-1 text-sm text-slate-500">Sign in to your account</p>
        </div>
        <form onSubmit={submit} className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <label htmlFor="email" className="block text-xs font-medium text-slate-600">
            Email
          </label>
          <input
            id="email"
            type="email"
            autoFocus
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-slate-500"
          />
          <label htmlFor="password" className="mt-4 block text-xs font-medium text-slate-600">
            Password
          </label>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-slate-500"
          />
          {err && <p className="mt-2 text-xs text-red-600">{err}</p>}
          <button
            type="submit"
            disabled={busy || !email.trim() || !password}
            className="mt-5 w-full rounded-lg bg-slate-800 px-3 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
          >
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
        <p className="mt-4 rounded-lg bg-white/60 p-3 text-center text-[11px] leading-relaxed text-slate-500">
          <span className="font-medium text-slate-600">Demo accounts:</span> any seeded customer
          email (e.g. <code className="font-mono">liam.chen@outlook.com</code>,{' '}
          <code className="font-mono">emma.johnson@gmail.com</code>) with password{' '}
          <code className="font-mono">demo1234</code>.
        </p>
      </div>
    </div>
  );
}
