'use client';

import { useState } from 'react';
import { api } from '@/lib/api';
import type { TradeSide } from '@/lib/types';

interface Props {
  onTradeExecuted: () => void;
}

export function TradeBar({ onTradeExecuted }: Props) {
  const [ticker, setTicker] = useState('');
  const [quantity, setQuantity] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async (side: TradeSide) => {
    setError(null);
    const tk = ticker.trim().toUpperCase();
    const qty = Number(quantity);
    if (!tk) {
      setError('Ticker required');
      return;
    }
    if (!Number.isFinite(qty) || qty <= 0) {
      setError('Quantity must be > 0');
      return;
    }
    setSubmitting(true);
    try {
      await api.trade(tk, qty, side);
      setTicker('');
      setQuantity('');
      onTradeExecuted();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Trade failed';
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <footer className="flex items-center gap-3 border-t border-gray-800 bg-[#0f1620] px-4 py-2">
      <input
        type="text"
        placeholder="TICKER"
        value={ticker}
        onChange={(e) => setTicker(e.target.value.toUpperCase())}
        className="w-28 rounded border border-gray-700 bg-[#0d1117] px-2 py-1 text-sm uppercase text-white placeholder-gray-500 focus:border-[#209dd7] focus:outline-none"
      />
      <input
        type="number"
        placeholder="Qty"
        step="any"
        min="0"
        value={quantity}
        onChange={(e) => setQuantity(e.target.value)}
        className="w-32 rounded border border-gray-700 bg-[#0d1117] px-2 py-1 text-sm text-white placeholder-gray-500 focus:border-[#209dd7] focus:outline-none"
      />
      <button
        onClick={() => submit('buy')}
        disabled={submitting}
        className="rounded bg-[#209dd7] px-4 py-1 text-sm font-semibold text-white transition hover:bg-[#1b89bd] disabled:opacity-50"
      >
        Buy
      </button>
      <button
        onClick={() => submit('sell')}
        disabled={submitting}
        className="rounded bg-[#ecad0a] px-4 py-1 text-sm font-semibold text-black transition hover:bg-[#d49a08] disabled:opacity-50"
      >
        Sell
      </button>
      <span className="flex-1" />
      {error && (
        <span className="max-w-xs truncate rounded border border-red-700 bg-red-950/60 px-2 py-1 text-xs text-red-300">
          {error}
        </span>
      )}
    </footer>
  );
}
