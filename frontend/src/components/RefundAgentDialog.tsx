// The customer refund AI agent, shown as a popup dialog over the storefront.
// The conversation (messages) is owned by the parent and persisted per-customer,
// so chat history survives closing the dialog and reloading. Eligibility is still
// decided server-side by the deterministic policy engine.
import { useEffect, useRef, useState } from 'react';
import { api, UnauthorizedError } from '../services/api';
import type { Order } from '../types';
import ChatWindow from './ChatWindow';
import type { ChatMessage } from './MessageBubble';

const nextId = (): string =>
  typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `m${Date.now()}-${Math.round(Math.random() * 1e9)}`;

export default function RefundAgentDialog({
  order,
  orderNonce,
  messages,
  setMessages,
  onClear,
  onClose,
  onDecision,
}: {
  order?: Order | null; // omitted when opened from the floating launcher
  // Bumped by the parent every time an order is (re)selected for the assistant,
  // so we re-prefill the prompt even when the dialog is already open.
  orderNonce?: number;
  messages: ChatMessage[];
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
  onClear: () => void;
  onClose: () => void; // closes the popup (and refreshes orders)
  onDecision: () => void; // refresh orders after a decision (status may have changed)
}) {
  const [input, setInput] = useState(
    order ? `I'd like a refund for my ${order.product_name} (order ${order.id}).` : '',
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const taRef = useRef<HTMLTextAreaElement>(null);

  function autoGrow(el: HTMLTextAreaElement) {
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 128)}px`;
    // Only show a scrollbar once the content actually exceeds the max height.
    el.style.overflowY = el.scrollHeight > 128 ? 'auto' : 'hidden';
  }

  // Pre-fill the default refund prompt whenever an order is (re)selected for the
  // assistant — including while the dialog is already open in the background.
  useEffect(() => {
    if (order) {
      setInput(`I'd like a refund for my ${order.product_name} (order ${order.id}).`);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orderNonce]);

  // Keep the textarea sized to its content (also covers the pre-fill above).
  useEffect(() => {
    if (taRef.current) autoGrow(taRef.current);
  }, [input]);

  async function send(text: string) {
    if (!text.trim() || loading) return;
    setError(null);
    if (taRef.current) taRef.current.style.height = 'auto';
    setMessages((m) => [...m, { id: nextId(), role: 'user', text }]);
    setInput('');
    setLoading(true);
    try {
      const res = await api.chat({ message: text, order_id: order ? order.id : null });
      setMessages((m) => [
        ...m,
        {
          id: nextId(),
          role: 'agent',
          text: res.reply,
          decision: res.decision ?? null,
          reason: res.reason,
          traceId: res.trace_id ?? undefined,
        },
      ]);
      // A decision (single or multi-item) may have changed order statuses —
      // refresh the cards now, without waiting for the dialog to close.
      if (res.decision || (res.results && res.results.length)) onDecision();
    } catch (e) {
      if (e instanceof UnauthorizedError) {
        setError('Your session expired. Please close and sign in again.');
      } else {
        setError(String(e));
        setMessages((m) => [...m, { id: nextId(), role: 'agent', text: 'Sorry — the request failed.' }]);
      }
    } finally {
      setLoading(false);
    }
  }

  // Anchored popup panel above the circular launcher (which stays visible).
  return (
    <div className="fixed bottom-24 right-4 z-50 flex h-[70vh] max-h-[600px] w-[calc(100vw-2rem)] max-w-sm flex-col overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-slate-200 sm:right-6">
      <div className="flex h-full flex-col">
        {/* Header */}
        <div className="flex items-center justify-between gap-2 border-b border-slate-200 bg-slate-800 px-4 py-3 text-white">
          <div className="min-w-0">
            <div className="text-sm font-semibold">Refund Assistant</div>
            <div className="truncate text-xs text-slate-300">
              {order ? `${order.product_name} · order #${order.id}` : 'How can I help with your refund?'}
            </div>
          </div>
          <div className="flex items-center gap-1">
            {messages.length > 0 && (
              <button
                onClick={onClear}
                title="Clear chat history"
                className="rounded-lg px-2 py-1 text-xs text-slate-300 hover:bg-slate-700 hover:text-white"
              >
                Clear
              </button>
            )}
            <button
              onClick={onClose}
              aria-label="Close"
              className="rounded-lg px-2 py-1 text-slate-300 hover:bg-slate-700 hover:text-white"
            >
              ✕
            </button>
          </div>
        </div>

        <ChatWindow messages={messages} loading={loading} />
        {error && <div className="px-4 py-1 text-xs text-red-600">{error}</div>}

        <form
          className="flex items-end gap-2 border-t border-slate-200 bg-white p-3"
          onSubmit={(e) => {
            e.preventDefault();
            void send(input);
          }}
        >
          <textarea
            ref={taRef}
            rows={1}
            className="max-h-32 flex-1 resize-none overflow-hidden rounded-lg border border-slate-300 px-3 py-2 text-sm leading-snug focus:border-slate-500 focus:outline-none"
            placeholder="Describe your issue…  (Shift+Enter for a new line)"
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              autoGrow(e.target);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                void send(input);
              }
            }}
            disabled={loading}
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="rounded-lg bg-slate-800 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
          >
            Send
          </button>
        </form>
      </div>
    </div>
  );
}
