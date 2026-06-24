// Admin dashboard: Traces (AI chat search + list + detail), Escalations queue,
// and the Refund Policy editor. All data uses the admin bearer token; a 401
// anywhere drops back to the login.
import { useCallback, useEffect, useState } from 'react';
import { api, UnauthorizedError } from '../api';
import EscalationQueue from '../components/EscalationQueue';
import PolicyPanel from '../components/PolicyPanel';
import TraceDetail from '../components/TraceDetail';
import TraceList from '../components/TraceList';
import TraceSearchBox from '../components/TraceSearchBox';
import type {
  Escalation,
  TraceDetail as TraceDetailT,
  TraceFilter,
  TraceSummary,
} from '../types';

type Tab = 'traces' | 'escalations' | 'policy';

function filterChips(f: TraceFilter): string[] {
  const c: string[] = [];
  if (f.decision) c.push(f.decision);
  if (f.customer_name) c.push(`👤 ${f.customer_name}`);
  if (f.category) c.push(f.category);
  if (f.product) c.push(`"${f.product}"`);
  if (f.rule) c.push(f.rule);
  if (f.status) c.push(f.status);
  if (f.created_after) c.push(`after ${f.created_after}`);
  if (f.created_before) c.push(`before ${f.created_before}`);
  return c;
}

export default function DashboardPage({ onSignOut }: { onSignOut: () => void }) {
  const [tab, setTab] = useState<Tab>('traces');
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [escalations, setEscalations] = useState<Escalation[]>([]);
  const [selected, setSelected] = useState<TraceDetailT | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [interpreted, setInterpreted] = useState<TraceFilter | null>(null); // active search

  const onAuthError = useCallback(() => onSignOut(), [onSignOut]);

  // Poll the escalation queue on ALL tabs so the tab badge stays current.
  const loadEscalations = useCallback(() => {
    api
      .getEscalations()
      .then(setEscalations)
      .catch((e) => {
        if (e instanceof UnauthorizedError) onAuthError();
      });
  }, [onAuthError]);

  useEffect(() => {
    loadEscalations();
    const id = setInterval(loadEscalations, 5000);
    return () => clearInterval(id);
  }, [loadEscalations]);

  const showRecent = useCallback(() => {
    setError(null);
    setInterpreted(null);
    api
      .getTraces()
      .then(setTraces)
      .catch((e) => (e instanceof UnauthorizedError ? onAuthError() : setError(String(e))));
  }, [onAuthError]);

  useEffect(() => {
    if (tab === 'traces') showRecent();
  }, [tab, showRecent]);

  // Live-update the recent list every 5s so new refunds appear without a reload.
  // Paused while a search is active (interpreted != null) so results stay stable.
  useEffect(() => {
    if (tab !== 'traces' || interpreted !== null) return;
    const id = setInterval(() => {
      api
        .getTraces()
        .then(setTraces)
        .catch((e) => {
          if (e instanceof UnauthorizedError) onAuthError();
        });
    }, 5000);
    return () => clearInterval(id);
  }, [tab, interpreted, onAuthError]);

  function select(id: string) {
    setError(null);
    api
      .getTrace(id)
      .then(setSelected)
      .catch((e) => (e instanceof UnauthorizedError ? onAuthError() : setError(String(e))));
  }

  const tabBtn = (key: Tab, label: string, badge = 0) => (
    <button
      onClick={() => setTab(key)}
      className={`relative rounded-lg px-3 py-1.5 text-sm font-medium transition-colors ${
        tab === key ? 'bg-slate-800 text-white' : 'text-slate-600 hover:bg-slate-100'
      }`}
    >
      {label}
      {badge > 0 && (
        <span className="ml-1.5 inline-flex min-w-[1.25rem] items-center justify-center rounded-full bg-red-600 px-1.5 py-0.5 text-[11px] font-bold leading-none text-white">
          {badge}
        </span>
      )}
    </button>
  );

  const chips = interpreted ? filterChips(interpreted) : [];

  return (
    <div className="flex h-screen flex-col bg-slate-50">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-3">
        <h1 className="text-lg font-semibold text-slate-800">Refund Admin</h1>
        <nav className="flex items-center gap-2">
          {tabBtn('traces', 'Traces')}
          {tabBtn('escalations', 'Escalations', escalations.length)}
          {tabBtn('policy', 'Refund Policy')}
          <button
            onClick={onSignOut}
            className="ml-2 rounded-lg border border-slate-300 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-100"
          >
            Sign out
          </button>
        </nav>
      </header>

      <main className="min-h-0 flex-1">
        {tab === 'policy' ? (
          <PolicyPanel onAuthError={onAuthError} />
        ) : tab === 'escalations' ? (
          <EscalationQueue items={escalations} onAuthError={onAuthError} onResolved={loadEscalations} />
        ) : (
          <div className="mx-auto grid h-full max-w-6xl grid-cols-1 gap-4 p-4 lg:grid-cols-[2fr_3fr]">
            <div className="flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white">
              <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-3 py-2">
                {interpreted ? (
                  <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                    {chips.length > 0 ? (
                      chips.map((c) => (
                        <span
                          key={c}
                          className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600"
                        >
                          {c}
                        </span>
                      ))
                    ) : (
                      <span className="text-xs text-slate-400">No filters detected — showing matches</span>
                    )}
                    <span className="text-[11px] text-slate-400">({traces.length})</span>
                  </div>
                ) : (
                  <h2 className="flex items-center gap-1.5 text-sm font-semibold text-slate-700">
                    Traces ({traces.length})
                    <span className="flex items-center gap-1 text-[10px] font-normal text-emerald-600">
                      <span className="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
                      live
                    </span>
                  </h2>
                )}
                {interpreted && (
                  <button
                    onClick={showRecent}
                    className="shrink-0 rounded-lg border border-slate-300 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-100"
                  >
                    Show all traces
                  </button>
                )}
              </div>

              <div className="min-h-0 flex-1 overflow-y-auto">
                <TraceList traces={traces} selectedId={selected?.trace_id ?? null} onSelect={select} />
              </div>

              {/* AI chat search at the bottom */}
              <TraceSearchBox
                onAuthError={onAuthError}
                onResults={(results, interp) => {
                  setTraces(results);
                  setInterpreted(interp);
                }}
              />
            </div>

            <div className="flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white">
              {error && <div className="px-4 py-2 text-xs text-red-600">{error}</div>}
              {selected ? (
                <TraceDetail trace={selected} />
              ) : (
                <p className="m-auto p-8 text-center text-sm text-slate-400">
                  Select a trace to inspect its steps, tool calls, retries, latency, and cost.
                </p>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
