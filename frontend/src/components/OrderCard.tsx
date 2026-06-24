// A single order rendered as a clean storefront card. Clicking it opens the order
// details popup.
import type { Order, RefundStatus } from '../types';

const CATEGORY_EMOJI: Record<string, string> = {
  Electronics: '🎧',
  Clothing: '👕',
  Home: '🏠',
  'Software/Digital': '💿',
  Books: '📚',
  Beauty: '💄',
  Toys: '🧸',
};

const STATUS_LABEL: Record<RefundStatus, string> = {
  none: 'Delivered',
  requested: 'Refund requested',
  refunded: 'Refunded',
  denied: 'Refund denied',
  escalated: 'Refund under review',
};

const STATUS_STYLE: Record<RefundStatus, string> = {
  none: 'bg-slate-100 text-slate-600',
  requested: 'bg-blue-100 text-blue-700',
  refunded: 'bg-green-100 text-green-700',
  denied: 'bg-red-100 text-red-700',
  escalated: 'bg-amber-100 text-amber-700',
};

function fmtDate(iso: string | null): string {
  if (!iso) return 'Not yet delivered';
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

export default function OrderCard({ order, onClick }: { order: Order; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="flex w-full gap-4 rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm transition-shadow hover:shadow-md"
    >
      <div className="flex h-20 w-20 flex-shrink-0 items-center justify-center rounded-lg bg-slate-100 text-3xl">
        {CATEGORY_EMOJI[order.category] ?? '📦'}
      </div>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-start justify-between gap-2">
          <h3 className="truncate font-medium text-slate-800">{order.product_name}</h3>
          <span className="shrink-0 text-sm font-semibold text-slate-800">${order.price.toFixed(2)}</span>
        </div>
        <p className="text-xs text-slate-500">{order.category} · Order #{order.id}</p>
        <div className="mt-1 flex items-center gap-2">
          <span className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${STATUS_STYLE[order.refund_status]}`}>
            {STATUS_LABEL[order.refund_status]}
          </span>
          <span className="text-[11px] text-slate-400">{fmtDate(order.delivery_date)}</span>
        </div>
        <div className="mt-auto pt-3 text-xs font-medium text-slate-400">View details →</div>
      </div>
    </button>
  );
}
