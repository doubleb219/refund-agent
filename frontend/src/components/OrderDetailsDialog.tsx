// Order details popup — shown when a customer clicks an order card. Read-only
// info, plus an option to start a refund for this order with the assistant.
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

function fmtDate(iso: string | null): string {
  if (!iso) return 'Not yet delivered';
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-3 py-1.5">
      <dt className="text-slate-400">{label}</dt>
      <dd className="text-right font-medium text-slate-700">{value}</dd>
    </div>
  );
}

export default function OrderDetailsDialog({
  order,
  onClose,
  onRequestRefund,
}: {
  order: Order;
  onClose: () => void;
  onRequestRefund: () => void;
}) {
  const digital = order.digital_product
    ? order.accessed
      ? 'Yes — accessed'
      : 'Yes — not accessed'
    : 'No';

  return (
    <div
      className="fixed inset-0 z-40 flex items-center justify-center bg-black/40 p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-md overflow-hidden rounded-2xl bg-white shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 p-4">
          <div className="flex items-center gap-3">
            <div className="flex h-14 w-14 items-center justify-center rounded-lg bg-slate-100 text-2xl">
              {CATEGORY_EMOJI[order.category] ?? '📦'}
            </div>
            <div>
              <h2 className="font-semibold text-slate-800">{order.product_name}</h2>
              <p className="text-xs text-slate-500">Order #{order.id}</p>
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close"
            className="rounded-lg px-2 py-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            ✕
          </button>
        </div>

        <dl className="divide-y divide-slate-100 px-4 py-2 text-sm">
          <Row label="Price" value={`$${order.price.toFixed(2)}`} />
          <Row label="Category" value={order.category} />
          <Row label="Status" value={STATUS_LABEL[order.refund_status]} />
          <Row label="Ordered" value={fmtDate(order.order_date)} />
          <Row label="Delivered" value={fmtDate(order.delivery_date)} />
          <Row label="Final sale" value={order.final_sale ? 'Yes' : 'No'} />
          <Row label="Digital product" value={digital} />
          <Row label="Reported damaged" value={order.damaged_flag ? 'Yes' : 'No'} />
        </dl>

        <div className="flex justify-end gap-2 border-t border-slate-200 p-3">
          <button
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-50"
          >
            Close
          </button>
          {order.refund_status !== 'refunded' && (
            <button
              onClick={onRequestRefund}
              className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-700"
            >
              Refund with assistant
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
