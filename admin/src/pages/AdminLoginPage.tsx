// Admin sign-in (username + password). On success we store the admin bearer
// token and enter the dashboard. The server verifies credentials; the token is
// what unlocks the gated /traces* and /policy endpoints.
import { useState } from 'react';
import { api, clearToken, setToken, UnauthorizedError } from '../api';

export default function AdminLoginPage({ onSuccess }: { onSuccess: () => void }) {
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const res = await api.login(username.trim(), password);
      setToken(res.token);
      onSuccess();
    } catch (e) {
      clearToken();
      setErr(
        e instanceof UnauthorizedError
          ? 'Invalid admin credentials.'
          : `Could not reach the server: ${String(e)}`,
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-900 p-6">
      <form
        onSubmit={submit}
        className="w-full max-w-sm rounded-xl border border-slate-700 bg-slate-800 p-6 text-slate-100 shadow-xl"
      >
        <h1 className="text-lg font-semibold">Refund Admin</h1>
        <p className="mt-1 text-sm text-slate-400">Restricted — staff sign in.</p>

        <label htmlFor="username" className="mt-5 block text-xs font-medium text-slate-300">
          Username
        </label>
        <input
          id="username"
          autoFocus
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          className="mt-1 w-full rounded-lg border border-slate-600 bg-slate-900 px-3 py-2 text-sm outline-none focus:border-slate-400"
        />
        <label htmlFor="password" className="mt-4 block text-xs font-medium text-slate-300">
          Password
        </label>
        <input
          id="password"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="mt-1 w-full rounded-lg border border-slate-600 bg-slate-900 px-3 py-2 text-sm outline-none focus:border-slate-400"
        />
        {err && <p className="mt-2 text-xs text-red-400">{err}</p>}
        <button
          type="submit"
          disabled={busy || !username.trim() || !password}
          className="mt-5 w-full rounded-lg bg-amber-500 px-3 py-2 text-sm font-medium text-slate-900 hover:bg-amber-400 disabled:opacity-50"
        >
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
        <p className="mt-3 text-[11px] text-slate-500">
          Demo: <code className="font-mono">admin</code> / <code className="font-mono">admin1234</code>{' '}
          (set <code className="font-mono">ADMIN_USERNAME</code> /{' '}
          <code className="font-mono">ADMIN_PASSWORD</code> to change).
        </p>
      </form>
    </div>
  );
}
