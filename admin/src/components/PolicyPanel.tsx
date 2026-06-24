// Admin refund-policy management: tunable parameters, editable published rules
// (add / edit / delete), and the written policy document (edit + import).
//
// Note: the deterministic decision engine stays authoritative in code — these are
// the published policy text/parameters, which is what keeps decisions
// injection-proof (RULE 8/9). Editing a rule's text/outcome updates the published
// policy shown here; it does not rewrite the engine's precedence logic.
import { useCallback, useEffect, useState } from 'react';
import { api, UnauthorizedError } from '../api';
import type { Policy, PolicyRule } from '../types';

const OUTCOMES = ['DENY', 'ESCALATE', '(structural)'];

export default function PolicyPanel({ onAuthError }: { onAuthError: () => void }) {
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [threshold, setThreshold] = useState('');
  const [windowDays, setWindowDays] = useState('');
  const [doc, setDoc] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [newRule, setNewRule] = useState({ rule: '', text: '', outcome: 'DENY' });

  const apply = useCallback((p: Policy) => {
    setPolicy(p);
    setThreshold(String(p.review_threshold));
    setWindowDays(String(p.window_days));
    setDoc(p.policy_markdown);
  }, []);

  const handle = useCallback(
    (e: unknown) => (e instanceof UnauthorizedError ? onAuthError() : setError(String(e))),
    [onAuthError],
  );

  const load = useCallback(() => {
    setError(null);
    api.getPolicy().then(apply).catch(handle);
  }, [apply, handle]);

  useEffect(() => {
    load();
  }, [load]);

  async function run(fn: () => Promise<Policy>, ok: string) {
    setBusy(true);
    setError(null);
    setStatus(null);
    try {
      apply(await fn());
      setStatus(ok);
    } catch (e) {
      handle(e);
    } finally {
      setBusy(false);
    }
  }

  function saveParams(e: React.FormEvent) {
    e.preventDefault();
    const t = Number(threshold);
    const w = Number(windowDays);
    if (!Number.isFinite(t) || t <= 0) return setError('Review threshold must be positive.');
    if (!Number.isInteger(w) || w < 1) return setError('Refund window must be a whole number ≥ 1.');
    void run(() => api.updatePolicy({ review_threshold: t, window_days: w }), 'Parameters saved.');
  }

  function addRule(e: React.FormEvent) {
    e.preventDefault();
    if (!newRule.rule.trim() || !newRule.text.trim()) return;
    void run(() => api.addPolicyRule(newRule), 'Rule added.').then(() =>
      setNewRule({ rule: '', text: '', outcome: 'DENY' }),
    );
  }

  function importFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setDoc(String(reader.result ?? ''));
    reader.readAsText(file);
    setStatus('File loaded — review and click “Save document”.');
  }

  if (!policy) {
    return (
      <div className="p-6 text-sm text-slate-400">
        {error ? <span className="text-red-600">{error}</span> : 'Loading policy…'}
      </div>
    );
  }

  return (
    <div className="mx-auto h-full max-w-4xl space-y-4 overflow-auto p-4">
      {(status || error) && (
        <div className={`text-xs ${error ? 'text-red-600' : 'text-emerald-600'}`}>{error ?? status}</div>
      )}

      {/* Tunable parameters */}
      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="text-sm font-semibold text-slate-700">Tunable parameters</h2>
        <p className="mt-1 text-xs text-slate-500">Fed to the engine on every decision.</p>
        <form onSubmit={saveParams} className="mt-3 flex flex-wrap items-end gap-3">
          <label className="block">
            <span className="text-xs font-medium text-slate-600">Review threshold (USD)</span>
            <input
              type="number" min="0" step="0.01" value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
              className="mt-1 w-36 rounded-lg border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-slate-500"
            />
          </label>
          <label className="block">
            <span className="text-xs font-medium text-slate-600">Refund window (days)</span>
            <input
              type="number" min="1" step="1" value={windowDays}
              onChange={(e) => setWindowDays(e.target.value)}
              className="mt-1 w-32 rounded-lg border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-slate-500"
            />
          </label>
          <button
            type="submit" disabled={busy}
            className="rounded-lg bg-slate-800 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
          >
            Save
          </button>
        </form>
      </section>

      {/* Editable rules */}
      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="text-sm font-semibold text-slate-700">Policy rules</h2>
        <p className="mt-1 text-xs text-slate-500">
          The published policy. Edit text/outcome, add, or remove rules. (The engine’s decision
          precedence stays in code for safety.)
        </p>
        <div className="mt-3 space-y-2">
          {policy.rules.map((r) => (
            <RuleRow key={r.id} rule={r} busy={busy} onSave={run} />
          ))}
        </div>

        {/* Add rule */}
        <form onSubmit={addRule} className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
          <input
            value={newRule.rule} onChange={(e) => setNewRule({ ...newRule, rule: e.target.value })}
            placeholder="RULE 10" className="w-24 rounded-lg border border-slate-300 px-2 py-1.5 text-xs outline-none focus:border-slate-500"
          />
          <input
            value={newRule.text} onChange={(e) => setNewRule({ ...newRule, text: e.target.value })}
            placeholder="New rule statement…" className="min-w-[12rem] flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-xs outline-none focus:border-slate-500"
          />
          <select
            value={newRule.outcome} onChange={(e) => setNewRule({ ...newRule, outcome: e.target.value })}
            className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs outline-none focus:border-slate-500"
          >
            {OUTCOMES.map((o) => <option key={o} value={o}>{o}</option>)}
          </select>
          <button
            type="submit" disabled={busy || !newRule.rule.trim() || !newRule.text.trim()}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            + Add rule
          </button>
        </form>
      </section>

      {/* Written policy document */}
      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-700">Written policy (policy.md)</h2>
          <label className="cursor-pointer rounded-lg border border-slate-300 px-3 py-1 text-xs text-slate-600 hover:bg-slate-50">
            Import .md
            <input type="file" accept=".md,.markdown,.txt,text/markdown,text/plain" onChange={importFile} className="hidden" />
          </label>
        </div>
        <textarea
          value={doc}
          onChange={(e) => setDoc(e.target.value)}
          spellCheck={false}
          className="mt-3 h-72 w-full rounded-lg border border-slate-300 p-3 font-mono text-xs leading-relaxed outline-none focus:border-slate-500"
        />
        <div className="mt-2 flex items-center gap-3">
          <button
            onClick={() => run(() => api.updatePolicyDocument(doc), 'Document saved.')}
            disabled={busy || doc === policy.policy_markdown}
            className="rounded-lg bg-slate-800 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
          >
            Save document
          </button>
          {doc !== policy.policy_markdown && (
            <button onClick={() => setDoc(policy.policy_markdown)} className="text-xs text-slate-500 hover:text-slate-700">
              Revert
            </button>
          )}
        </div>
      </section>
    </div>
  );
}

function RuleRow({
  rule,
  busy,
  onSave,
}: {
  rule: PolicyRule;
  busy: boolean;
  onSave: (fn: () => Promise<Policy>, ok: string) => Promise<void>;
}) {
  const [text, setText] = useState(rule.text);
  const [outcome, setOutcome] = useState(rule.outcome);
  const dirty = text !== rule.text || outcome !== rule.outcome;

  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="w-16 shrink-0 font-mono text-xs text-slate-500">{rule.rule}</span>
      <input
        value={text}
        onChange={(e) => setText(e.target.value)}
        className="min-w-[12rem] flex-1 rounded-lg border border-slate-200 px-2 py-1.5 text-xs outline-none focus:border-slate-500"
      />
      <select
        value={outcome}
        onChange={(e) => setOutcome(e.target.value)}
        className="rounded-lg border border-slate-200 px-2 py-1.5 text-xs outline-none focus:border-slate-500"
      >
        {[...new Set([...OUTCOMES, outcome])].map((o) => (
          <option key={o} value={o}>{o}</option>
        ))}
      </select>
      <button
        onClick={() => onSave(() => api.updatePolicyRule(rule.id, { rule: rule.rule, text, outcome }), 'Rule updated.')}
        disabled={busy || !dirty}
        className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50 disabled:opacity-40"
      >
        Save
      </button>
      <button
        onClick={() => onSave(() => api.deletePolicyRule(rule.id), 'Rule deleted.')}
        disabled={busy}
        className="rounded-lg border border-red-200 px-2.5 py-1.5 text-xs text-red-600 hover:bg-red-50 disabled:opacity-40"
      >
        Delete
      </button>
    </div>
  );
}
