// Admin app shell: validates any stored admin token, then shows the login or the
// dashboard.
import { useEffect, useState } from 'react';
import { api, clearToken, hasToken, UnauthorizedError } from './api';
import AdminLoginPage from './pages/AdminLoginPage';
import DashboardPage from './pages/DashboardPage';

export default function App() {
  const [authed, setAuthed] = useState<boolean>(false);
  const [checking, setChecking] = useState<boolean>(hasToken());

  useEffect(() => {
    if (!hasToken()) return;
    // Validate the stored token with a cheap admin call.
    api
      .getPolicy()
      .then(() => setAuthed(true))
      .catch((e) => {
        if (e instanceof UnauthorizedError) clearToken();
      })
      .finally(() => setChecking(false));
  }, []);

  function signOut() {
    clearToken();
    setAuthed(false);
  }

  if (checking) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-900 text-sm text-slate-400">
        Loading…
      </div>
    );
  }

  return authed ? (
    <DashboardPage onSignOut={signOut} />
  ) : (
    <AdminLoginPage onSuccess={() => setAuthed(true)} />
  );
}
