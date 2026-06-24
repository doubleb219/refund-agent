// Customer storefront shell: validates any stored token, then shows either the
// login page or the customer's storefront.
import { useEffect, useState } from 'react';
import LoginPage from './pages/LoginPage';
import StorePage from './pages/StorePage';
import { api, clearToken, hasToken } from './services/api';
import type { Customer } from './types';

export default function App() {
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [checking, setChecking] = useState<boolean>(hasToken());

  useEffect(() => {
    if (!hasToken()) return;
    api
      .me()
      .then(setCustomer)
      .catch(() => clearToken())
      .finally(() => setChecking(false));
  }, []);

  function logout() {
    clearToken();
    setCustomer(null);
  }

  if (checking) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-100 text-sm text-slate-400">
        Loading…
      </div>
    );
  }

  return customer ? (
    <StorePage customer={customer} onLogout={logout} />
  ) : (
    <LoginPage onSuccess={setCustomer} />
  );
}
