'use client';

import { FormEvent, useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import type { ChatOut } from '@/lib/types';

interface UiMessage {
  role: 'user' | 'assistant';
  text: string;
  actions?: ChatOut;
}

function ActionChips({ actions }: { actions: ChatOut }) {
  return (
    <div className="mt-2 flex flex-wrap gap-1">
      {actions.trades_executed.map((t, i) => (
        <span
          key={`t-${i}`}
          className="rounded border border-green-700 bg-green-950/60 px-2 py-0.5 text-xs text-green-300"
        >
          {t.side === 'buy' ? 'Bought' : 'Sold'} {t.quantity} {t.ticker} @ ${t.price.toFixed(2)}
        </span>
      ))}
      {actions.watchlist_changes_executed.map((w, i) => (
        <span
          key={`w-${i}`}
          className="rounded border border-[#209dd7] bg-[#0c2236] px-2 py-0.5 text-xs text-[#209dd7]"
        >
          {w.action === 'add' ? 'Added' : 'Removed'} {w.ticker} {w.action === 'add' ? 'to' : 'from'} watchlist
        </span>
      ))}
      {actions.trade_errors.map((e, i) => {
        const isWatchlist = e.side === '<add>' || e.side === '<remove>';
        const label = isWatchlist
          ? `Watchlist ${e.side.replace(/[<>]/g, '')} failed`
          : `Trade failed: ${e.ticker} ${e.side}`;
        return (
          <span
            key={`e-${i}`}
            className="rounded border border-red-700 bg-red-950/60 px-2 py-0.5 text-xs text-red-300"
          >
            {label}: {e.error}
          </span>
        );
      })}
    </div>
  );
}

export function ChatPanel() {
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [input, setInput] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, submitting]);

  const send = async (e: FormEvent) => {
    e.preventDefault();
    const text = input.trim();
    if (!text || submitting) return;
    setInput('');
    setMessages((m) => [...m, { role: 'user', text }]);
    setSubmitting(true);
    try {
      const resp = await api.chat(text);
      setMessages((m) => [
        ...m,
        { role: 'assistant', text: resp.assistant_message, actions: resp },
      ]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Chat failed';
      setMessages((m) => [...m, { role: 'assistant', text: `Error: ${msg}` }]);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <aside className="flex h-full flex-col border-l border-gray-800 bg-[#0f1620]">
      <div className="border-b border-gray-800 px-4 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-400">
          AI Assistant
        </h2>
      </div>
      <div ref={scrollRef} className="flex-1 overflow-y-auto p-3">
        {messages.length === 0 && (
          <div className="text-sm text-gray-500">
            Ask FinAlly about your portfolio, request trades, or have it manage your watchlist.
          </div>
        )}
        {messages.map((m, i) => (
          <div
            key={i}
            className={`mb-2 flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            <div
              className={`max-w-[85%] rounded-lg px-3 py-2 text-sm ${
                m.role === 'user'
                  ? 'bg-[#1a2742] text-white'
                  : 'bg-[#1c2330] text-gray-200'
              }`}
            >
              <div className="whitespace-pre-wrap break-words">{m.text}</div>
              {m.actions && <ActionChips actions={m.actions} />}
            </div>
          </div>
        ))}
        {submitting && (
          <div className="flex justify-start">
            <div className="rounded-lg bg-[#1c2330] px-3 py-2 text-sm text-gray-400">
              <span className="inline-block animate-pulse">FinAlly is thinking...</span>
            </div>
          </div>
        )}
      </div>
      <form onSubmit={send} className="flex gap-2 border-t border-gray-800 p-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask FinAlly..."
          className="flex-1 rounded border border-gray-700 bg-[#0d1117] px-2 py-1 text-sm text-white placeholder-gray-500 focus:border-[#209dd7] focus:outline-none"
        />
        <button
          type="submit"
          disabled={submitting}
          className="rounded bg-[#753991] px-4 py-1 text-sm font-semibold text-white transition hover:bg-[#5d2a78] disabled:opacity-50"
        >
          Send
        </button>
      </form>
    </aside>
  );
}
