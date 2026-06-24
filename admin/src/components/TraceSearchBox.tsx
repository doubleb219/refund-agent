// AI search chat for traces. The admin types a natural-language query; the
// backend parses it with the LLM into a filter and returns matching traces.
import { useRef, useState } from 'react';
import { api, UnauthorizedError } from '../api';
import type { TraceFilter, TraceSummary } from '../types';

export default function TraceSearchBox({
  onResults,
  onAuthError,
}: {
  onResults: (results: TraceSummary[], interpreted: TraceFilter, query: string) => void;
  onAuthError: () => void;
}) {
  const [query, setQuery] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const taRef = useRef<HTMLTextAreaElement>(null);

  function autoGrow(el: HTMLTextAreaElement) {
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 112)}px`;
    el.style.overflowY = el.scrollHeight > 112 ? 'auto' : 'hidden';
  }

  async function runSearch() {
    const q = query.trim();
    if (!q || busy) return;
    setBusy(true);
    setError(null);
    if (taRef.current) taRef.current.style.height = 'auto';
    try {
      const res = await api.searchTraces(q);
      onResults(res.results, res.interpreted, q);
      setQuery('');
    } catch (e) {
      if (e instanceof UnauthorizedError) onAuthError();
      else setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="border-t border-slate-200 bg-slate-50">
      {error && <div className="px-3 py-1 text-xs text-red-600">{error}</div>}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void runSearch();
        }}
        className="flex items-end gap-2 p-2"
      >
        <textarea
          ref={taRef}
          rows={1}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            autoGrow(e.target);
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              void runSearch();
            }
          }}
          disabled={busy}
          placeholder="Ask: denied electronics for Liam last week…  (Shift+Enter for a new line)"
          className="max-h-28 flex-1 resize-none overflow-hidden rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs leading-snug outline-none focus:border-slate-500"
        />
        <button
          type="submit"
          disabled={busy || !query.trim()}
          className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-700 disabled:opacity-50"
        >
          {busy ? '…' : 'Search'}
        </button>
      </form>
    </div>
  );
}
