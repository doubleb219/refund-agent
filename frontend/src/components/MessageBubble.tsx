// Renders a single chat message (user or agent). The customer sees only the
// conversation text — decision/reason/trace details are internal (admin-only) and
// are intentionally not shown here.
import type { Decision } from '../types';

export interface ChatMessage {
  id: string;
  role: 'user' | 'agent';
  text: string;
  // Carried internally (e.g. from saved history) but not displayed to the customer.
  decision?: Decision | null;
  reason?: string;
  traceId?: string;
}

export default function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === 'user';
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[80%] rounded-2xl px-4 py-2 text-sm shadow-sm ${
          isUser ? 'bg-slate-800 text-white' : 'bg-white text-slate-800 ring-1 ring-slate-200'
        }`}
      >
        <div className="whitespace-pre-wrap">{message.text}</div>
      </div>
    </div>
  );
}
