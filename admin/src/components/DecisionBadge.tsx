// Colored pill for a refund decision (approved / denied / escalated / none).
import type { Decision } from '../types';

const STYLES: Record<string, string> = {
  approved: 'bg-green-100 text-green-800 ring-green-600/20',
  denied: 'bg-red-100 text-red-800 ring-red-600/20',
  escalated: 'bg-amber-100 text-amber-800 ring-amber-600/20',
};

export default function DecisionBadge({ decision }: { decision?: Decision | string | null }) {
  const style = (decision && STYLES[decision]) || 'bg-slate-100 text-slate-700 ring-slate-500/20';
  const label = decision ? String(decision).toUpperCase() : 'NO DECISION';
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${style}`}
    >
      {label}
    </span>
  );
}
