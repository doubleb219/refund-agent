// Full detail of one trace: who/what/when, decision, metrics, message/reply,
// tool timeline (expandable), and agent steps (expandable).
import type { TraceDetail as Trace } from '../types';
import DecisionBadge from './DecisionBadge';
import JsonBlock from './JsonBlock';
import ToolTimeline from './ToolTimeline';

function Metric({ label, value }: { label: string; value: string | number | null }) {
  return (
    <div className="rounded-lg bg-slate-50 p-2">
      <div className="text-[10px] uppercase tracking-wide text-slate-400">{label}</div>
      <div className="text-sm font-medium text-slate-700">{value ?? '—'}</div>
    </div>
  );
}

function Field({ label, value }: { label: string; value: string | number | null }) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-wide text-slate-400">{label}</div>
      <div className="text-slate-700">{value ?? '—'}</div>
    </div>
  );
}

function fullTime(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

export default function TraceDetail({ trace }: { trace: Trace }) {
  return (
    <div className="space-y-4 overflow-y-auto p-4 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <DecisionBadge decision={trace.decision} />
        <span className="text-slate-500">{trace.reason}</span>
      </div>

      {/* Who requested what, and when */}
      <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 p-3">
        <Field
          label="Customer"
          value={
            trace.customer_name
              ? `${trace.customer_name}${trace.customer_id != null ? ` (#${trace.customer_id})` : ''}`
              : trace.customer_id != null
                ? `#${trace.customer_id}`
                : null
          }
        />
        <Field label="Email" value={trace.customer_email} />
        <Field
          label="Product"
          value={
            trace.product_name
              ? `${trace.product_name}${trace.order_id != null ? ` (order ${trace.order_id})` : ''}`
              : trace.order_id != null
                ? `Order ${trace.order_id}`
                : null
          }
        />
        <Field label="Time" value={fullTime(trace.created_at)} />
      </div>

      <div className="font-mono text-xs text-slate-400">{trace.trace_id}</div>

      <div className="grid grid-cols-3 gap-2">
        <Metric label="Latency" value={trace.latency_ms != null ? `${trace.latency_ms} ms` : null} />
        <Metric label="Retries" value={trace.retries} />
        <Metric label="Status" value={trace.status} />
        <Metric label={trace.tokens_actual ? 'Tokens' : 'Tokens (est)'} value={trace.token_estimate} />
        <Metric
          label={trace.tokens_actual ? 'Cost' : 'Cost (est)'}
          value={trace.cost_estimate != null ? `$${trace.cost_estimate.toFixed(5)}` : null}
        />
        <Metric label="Model" value={trace.model} />
        <Metric label="Policy rule" value={trace.policy_rule ?? null} />
      </div>

      <div>
        <h4 className="mb-1 font-semibold text-slate-600">Customer message</h4>
        <pre className="whitespace-pre-wrap rounded-lg bg-slate-50 p-2 text-xs text-slate-700">
          {trace.user_message}
        </pre>
      </div>

      <div>
        <h4 className="mb-1 font-semibold text-slate-600">Agent reply</h4>
        <p className="rounded-lg bg-slate-50 p-2 text-slate-700">{trace.reply}</p>
      </div>

      <div>
        <h4 className="mb-1 font-semibold text-slate-600">Tool timeline</h4>
        <ToolTimeline toolCalls={trace.tool_calls ?? []} />
      </div>

      <div>
        <h4 className="mb-1 font-semibold text-slate-600">Agent steps</h4>
        <ol className="space-y-1">
          {(trace.steps ?? []).map((s, i) => {
            const hasDetail = s.input != null || s.output != null;
            return (
              <li key={i} className="rounded bg-slate-50 text-xs">
                <details className="group">
                  <summary className="flex cursor-pointer list-none items-center justify-between px-2 py-1">
                    <span className="flex items-center gap-1.5 font-mono text-slate-700">
                      {hasDetail && (
                        <span className="text-slate-400 transition-transform group-open:rotate-90">▸</span>
                      )}
                      {!hasDetail && <span className="w-2" />}
                      {i + 1}. {String(s.node)}
                    </span>
                    <span className="text-slate-400">
                      {typeof s.latency_ms === 'number' ? `${s.latency_ms} ms` : ''}
                    </span>
                  </summary>
                  {hasDetail && (
                    <div className="border-t border-slate-200 px-2 pb-2">
                      <JsonBlock label="Input" value={s.input} />
                      <JsonBlock label="Output" value={s.output} />
                    </div>
                  )}
                </details>
              </li>
            );
          })}
        </ol>
      </div>

      {trace.exceptions != null && (
        <div>
          <h4 className="mb-1 font-semibold text-red-600">Exceptions</h4>
          <pre className="whitespace-pre-wrap rounded-lg bg-red-50 p-2 text-xs text-red-700">
            {JSON.stringify(trace.exceptions, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
