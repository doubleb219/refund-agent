// List of recorded agent traces; click to inspect. Shows who requested a refund
// on which product, when, plus decision / retry / latency at a glance.
import type { TraceSummary } from '../types';
import DecisionBadge from './DecisionBadge';

interface Props {
  traces: TraceSummary[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

function shortTime(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

export default function TraceList({ traces, selectedId, onSelect }: Props) {
  return (
    <ul className="divide-y divide-slate-100 overflow-y-auto">
      {traces.length === 0 && (
        <li className="p-4 text-sm text-slate-400">No traces yet — use the storefront to generate some.</li>
      )}
      {traces.map((t) => (
        <li key={t.trace_id}>
          <button
            onClick={() => onSelect(t.trace_id)}
            className={`flex w-full flex-col gap-1 p-3 text-left text-sm hover:bg-slate-50 ${
              selectedId === t.trace_id ? 'bg-slate-100' : ''
            }`}
          >
            <span className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-2">
                <DecisionBadge decision={t.decision} />
                <span className="font-medium text-slate-700">
                  {t.customer_name ?? `Customer ${t.customer_id ?? '—'}`}
                </span>
              </span>
              <span className="flex items-center gap-2 text-xs text-slate-400">
                {t.retries > 0 && (
                  <span className="rounded bg-amber-100 px-1.5 py-0.5 text-amber-700">↻{t.retries}</span>
                )}
                {t.status === 'error' && (
                  <span className="rounded bg-red-100 px-1.5 py-0.5 text-red-700">err</span>
                )}
                <span>{t.latency_ms ?? '—'} ms</span>
              </span>
            </span>
            <span className="flex items-center justify-between gap-2 text-xs text-slate-500">
              <span className="truncate">
                {t.product_name ?? (t.order_id != null ? `Order ${t.order_id}` : 'No order')}
              </span>
              <span className="shrink-0 text-slate-400">{shortTime(t.created_at)}</span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
