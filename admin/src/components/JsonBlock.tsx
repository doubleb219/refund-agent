// Renders a labelled input/output value (pretty-printed JSON, or a string as-is).
// Returns null for empty values so callers can spread it freely.
export default function JsonBlock({ label, value }: { label: string; value: unknown }) {
  if (value === undefined || value === null || value === '') return null;
  const text = typeof value === 'string' ? value : JSON.stringify(value, null, 2);
  return (
    <div className="mt-1.5">
      <div className="text-[10px] font-medium uppercase tracking-wide text-slate-400">{label}</div>
      <pre className="mt-0.5 max-h-60 overflow-auto whitespace-pre-wrap break-words rounded bg-slate-50 p-2 text-[11px] leading-relaxed text-slate-700">
        {text}
      </pre>
    </div>
  );
}
