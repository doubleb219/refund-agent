// Human-in-the-loop review queue: refunds the engine escalated (RULE 2 high
// value / RULE 6 damaged) that an admin must approve or deny. The list is owned
// by the dashboard (so the tab badge stays in sync); this renders it and resolves.
import { useState } from 'react';
import { api, UnauthorizedError } from '../api';
import type { Escalation } from '../types';

export default function EscalationQueue({
  items,
  onAuthError,
  onResolved,
}: {
  items: Escalation[];
  onAuthError: () => void;
  onResolved: () => void; // refresh the shared queue (and badge)
}) {
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  async function resolve(orderId: number, action: 'approve' | 'deny') {
    setBusyId(orderId);
    setError(null);
    try {
      await api.resolveEscalation(orderId, action);
      onResolved();
    } catch (e) {
      if (e instanceof UnauthorizedError) onAuthError();
      else setError(String(e));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="mx-auto h-full max-w-3xl overflow-auto p-4">
      <div className="mb-3 flex items-center gap-2">
        <h2 className="text-sm font-semibold text-slate-700">Refunds awaiting review ({items.length})</h2>
        <span className="flex items-center gap-1 text-[10px] text-emerald-600">
          <span className="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
          live
        </span>
      </div>

      {error && <p className="mb-2 text-xs text-red-600">{error}</p>}
      {items.length === 0 && (
        <p className="rounded-lg border border-dashed border-slate-300 p-8 text-center text-sm text-slate-400">
          No refunds awaiting review.
        </p>
      )}

      <ul className="space-y-3">
        {items.map((e) => (
          <li
            key={e.order_id}
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4"
          >
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="font-medium text-slate-800">{e.product_name}</span>
                <span className="text-xs text-slate-400">order #{e.order_id}</span>
              </div>
              <div className="mt-0.5 text-xs text-slate-500">
                {e.customer_name ?? `Customer ${e.customer_id}`}
                {e.customer_email ? ` · ${e.customer_email}` : ''} · ${e.price.toFixed(2)}
              </div>
              <div className="mt-1">
                <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-700">
                  {e.reason}
                </span>
              </div>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => resolve(e.order_id, 'deny')}
                disabled={busyId === e.order_id}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                Deny
              </button>
              <button
                onClick={() => resolve(e.order_id, 'approve')}
                disabled={busyId === e.order_id}
                className="rounded-lg bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                Approve
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
