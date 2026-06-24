// The customer's storefront: a top nav and their own orders as cards. Clicking a
// card opens its details; the refund AI agent is always available via the circular
// launcher pinned to the bottom-right.
import { useCallback, useEffect, useState } from 'react';
import type { ChatMessage } from '../components/MessageBubble';
import OrderCard from '../components/OrderCard';
import OrderDetailsDialog from '../components/OrderDetailsDialog';
import RefundAgentDialog from '../components/RefundAgentDialog';
import { api, UnauthorizedError } from '../services/api';
import type { ChatMessageOut, Customer, Order } from '../types';

// Map a persisted server message to the client chat-bubble shape.
function toChatMessage(m: ChatMessageOut): ChatMessage {
  return {
    id: `s${m.id}`,
    role: m.role,
    text: m.text,
    decision: m.decision ?? null,
    reason: m.reason ?? undefined,
    traceId: m.trace_id ?? undefined,
  };
}

export default function StorePage({
  customer,
  onLogout,
}: {
  customer: Customer;
  onLogout: () => void;
}) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailsOrder, setDetailsOrder] = useState<Order | null>(null);
  const [agentOpen, setAgentOpen] = useState(false);
  const [agentOrder, setAgentOrder] = useState<Order | null>(null);
  // Bumped each time an order is chosen for the assistant so the dialog re-prefills
  // its prompt even when it's already open.
  const [agentOrderNonce, setAgentOrderNonce] = useState(0);
  // Chat history is persisted server-side (DB). Load it once for this customer.
  const [messages, setMessages] = useState<ChatMessage[]>([]);

  useEffect(() => {
    api
      .getChat()
      .then((msgs) => setMessages(msgs.map(toChatMessage)))
      .catch(() => {
        /* non-fatal: start with an empty conversation */
      });
  }, [customer.id]);

  const load = useCallback(
    (silent = false) => {
      if (!silent) setLoading(true);
      api
        .myOrders()
        .then((o) => {
          setOrders(o);
          setError(null);
        })
        .catch((e) => (e instanceof UnauthorizedError ? onLogout() : setError(String(e))))
        .finally(() => {
          if (!silent) setLoading(false);
        });
    },
    [onLogout],
  );

  // Initial load, then poll quietly so status changes made elsewhere (e.g. an
  // admin approving an escalated refund) show up without a manual reload.
  useEffect(() => {
    load();
    const id = setInterval(() => load(true), 6000);
    return () => clearInterval(id);
  }, [load]);

  function openAgent(order: Order | null) {
    setAgentOrder(order);
    setAgentOpen(true);
    // Only an order-specific open should (re)fill the prompt; the bare launcher
    // (order === null) leaves whatever the customer was typing.
    if (order) setAgentOrderNonce((n) => n + 1);
  }

  function closeAgent() {
    setAgentOpen(false);
    setAgentOrder(null);
    load(true); // a refund may have changed an order's status
  }

  return (
    <div className="min-h-screen bg-slate-100">
      {/* Top nav */}
      <header className="sticky top-0 z-10 flex items-center justify-between bg-slate-800 px-6 py-3 text-white">
        <div className="text-lg font-bold">
          Shop<span className="text-amber-400">Smart</span>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <span className="hidden text-slate-300 sm:inline">
            Hello, {customer.name.split(' ')[0]}
            {customer.vip && <span className="ml-1 text-amber-400">★</span>}
          </span>
          <button
            onClick={onLogout}
            className="rounded-lg border border-slate-600 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
          >
            Sign out
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-4 py-6">
        <h1 className="mb-4 text-xl font-semibold text-slate-800">Your Orders</h1>

        {loading && <p className="text-sm text-slate-400">Loading your orders…</p>}
        {error && <p className="text-sm text-red-600">{error}</p>}
        {!loading && !error && orders.length === 0 && (
          <p className="text-sm text-slate-400">You have no orders.</p>
        )}

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {orders.map((o) => (
            <OrderCard key={o.id} order={o} onClick={() => setDetailsOrder(o)} />
          ))}
        </div>
      </main>

      {/* Order details popup */}
      {detailsOrder && (
        <OrderDetailsDialog
          order={detailsOrder}
          onClose={() => setDetailsOrder(null)}
          onRequestRefund={() => {
            const o = detailsOrder;
            setDetailsOrder(null);
            openAgent(o);
          }}
        />
      )}

      {/* Always-visible circular launcher (toggles the agent popup) */}
      <button
        onClick={() => (agentOpen ? closeAgent() : openAgent(null))}
        aria-label="Customer Refund Agent"
        title="Customer Refund Agent"
        className="fixed bottom-6 right-6 z-50 flex h-14 w-14 items-center justify-center rounded-full bg-slate-800 text-2xl text-white shadow-lg transition-transform hover:scale-105 hover:bg-slate-700"
      >
        {agentOpen ? '✕' : '💬'}
      </button>

      {agentOpen && (
        <RefundAgentDialog
          order={agentOrder}
          orderNonce={agentOrderNonce}
          messages={messages}
          setMessages={setMessages}
          onClear={() => {
            void api.clearChat().catch(() => {});
            setMessages([]);
          }}
          onClose={closeAgent}
          onDecision={() => load(true)}
        />
      )}
    </div>
  );
}
