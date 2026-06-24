// Timeline of tool calls within a trace: latency, attempts (retry indicator),
// errors. Click a row to expand its input and the result it returned.
import type { ToolCall } from '../types';
import JsonBlock from './JsonBlock';

export default function ToolTimeline({ toolCalls }: { toolCalls: ToolCall[] }) {
  if (!toolCalls.length) {
    return <p className="text-sm text-slate-400">No tool calls recorded.</p>;
  }
  return (
    <ol className="space-y-2">
      {toolCalls.map((tc, i) => (
        <li key={i} className="rounded-lg border border-slate-200 bg-white">
          <details className="group">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-2 p-2">
              <span className="flex items-center gap-1.5">
                <span className="text-slate-400 transition-transform group-open:rotate-90">▸</span>
                <span className="font-mono text-xs text-slate-700">{tc.name}</span>
              </span>
              <span className="flex items-center gap-2 text-xs text-slate-400">
                {tc.attempts > 1 && (
                  <span className="rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-700">
                    ↻ retry ×{tc.attempts - 1}
                  </span>
                )}
                {tc.error && (
                  <span className="rounded bg-red-100 px-1.5 py-0.5 font-medium text-red-700">error</span>
                )}
                <span>{tc.latency_ms} ms</span>
              </span>
            </summary>
            <div className="border-t border-slate-100 px-2 pb-2">
              <JsonBlock label="Input" value={tc.input} />
              <JsonBlock label="Returned" value={tc.output} />
              {tc.error && (
                <div className="mt-1.5">
                  <div className="text-[10px] font-medium uppercase tracking-wide text-red-400">Error</div>
                  <pre className="mt-0.5 whitespace-pre-wrap rounded bg-red-50 p-2 text-[11px] text-red-700">
                    {tc.error}
                  </pre>
                </div>
              )}
            </div>
          </details>
        </li>
      ))}
    </ol>
  );
}
