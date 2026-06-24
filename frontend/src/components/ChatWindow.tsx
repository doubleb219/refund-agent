// Scrollable conversation container; auto-scrolls to the latest message.
import { useEffect, useRef } from 'react';
import MessageBubble, { type ChatMessage } from './MessageBubble';

interface Props {
  messages: ChatMessage[];
  loading: boolean;
}

export default function ChatWindow({ messages, loading }: Props) {
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  return (
    <div className="flex-1 space-y-3 overflow-y-auto p-4">
      {messages.length === 0 && (
        <p className="mt-8 text-center text-sm text-slate-400">
          Describe your issue to start a refund request.
        </p>
      )}
      {messages.map((m) => (
        <MessageBubble key={m.id} message={m} />
      ))}
      {loading && <div className="px-2 text-sm text-slate-400">Agent is thinking…</div>}
      <div ref={endRef} />
    </div>
  );
}
