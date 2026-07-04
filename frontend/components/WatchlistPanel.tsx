'use client';

import { memo, useEffect, useRef, useState } from 'react';
import { Sparkline } from './Sparkline';
import type { PriceUpdate, SSEStatus, WatchlistItem } from '@/lib/types';

const FLASH_MS = 500;

interface Props {
  watchlist: WatchlistItem[];
  prices: Record<string, PriceUpdate>;
  selectedTicker: string | null;
  onSelect: (ticker: string) => void;
}

/** A single watchlist row with ticker, price, change %, sparkline, flash. */
function Row({
  item,
  priceUpdate,
  sparkData,
  selected,
  onSelect,
}: {
  item: WatchlistItem;
  priceUpdate: PriceUpdate | undefined;
  sparkData: number[];
  selected: boolean;
  onSelect: (ticker: string) => void;
}) {
  const [flashKey, setFlashKey] = useState(0);
  const lastDirRef = useRef<string | null>(null);

  useEffect(() => {
    const dir = priceUpdate?.direction ?? null;
    if (dir && dir !== 'flat' && dir !== lastDirRef.current) {
      lastDirRef.current = dir;
      setFlashKey((k) => k + 1);
    }
  }, [priceUpdate?.direction, priceUpdate?.timestamp, priceUpdate]);

  const flashClass =
    flashKey > 0 && priceUpdate?.direction === 'up'
      ? 'flash-up'
      : flashKey > 0 && priceUpdate?.direction === 'down'
        ? 'flash-down'
        : '';

  const cp = priceUpdate?.change_percent ?? item.change_percent ?? 0;
  const price = priceUpdate?.price ?? item.price ?? null;
  const pctColor =
    cp > 0
      ? 'text-green-400'
      : cp < 0
        ? 'text-red-400'
        : 'text-gray-400';

  return (
    <div
      key={flashKey}
      onClick={() => onSelect(item.ticker)}
      className={`flex cursor-pointer items-center justify-between gap-2 border-b border-gray-800 px-3 py-2 hover:bg-[#16202e] ${flashClass} ${
        selected ? 'bg-[#16202e]' : ''
      }`}
    >
      <div className="flex min-w-0 flex-col">
        <span className="text-sm font-bold text-white">{item.ticker}</span>
        <span className={`text-xs tabular-nums ${pctColor}`}>
          {cp > 0 ? '+' : ''}
          {cp.toFixed(2)}%
        </span>
      </div>
      <div className="flex items-center gap-2">
        <Sparkline data={sparkData} color={cp >= 0 ? '#22c55e' : '#ef4444'} />
        <span className="w-20 text-right text-sm tabular-nums text-gray-200">
          {price === null ? '—' : `$${price.toFixed(2)}`}
        </span>
      </div>
    </div>
  );
}

const RowMemo = memo(Row);

/**
 * Left column watchlist. Caller passes the SSE-derived prices map and an
 * observable list of watchlist tickers. Sparkline data is kept in a local
 * ring buffer here so flash logic is local too.
 */
export function WatchlistPanel({ watchlist, prices, selectedTicker, onSelect }: Props) {
  const buffers = useWatchBuffers(prices);

  return (
    <section className="flex h-full flex-col border-r border-gray-800 bg-[#0d1117]">
      <div className="border-b border-gray-800 px-4 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-400">Watchlist</h2>
      </div>
      <div className="flex-1 overflow-y-auto">
        {watchlist.length === 0 && (
          <div className="p-4 text-sm text-gray-500">No tickers yet</div>
        )}
        {watchlist.map((item) => (
          <RowMemo
            key={item.ticker}
            item={item}
            priceUpdate={prices[item.ticker]}
            sparkData={buffers.current[item.ticker] ?? []}
            selected={selectedTicker === item.ticker}
            onSelect={onSelect}
          />
        ))}
      </div>
    </section>
  );
}

/** Maintain a per-ticker rolling buffer (max 60 samples) of price points. */
function useWatchBuffers(prices: Record<string, PriceUpdate>) {
  const buffersRef = useRef<Record<string, number[]>>({});
  const [, force] = useState(0);

  useEffect(() => {
    let touched = false;
    for (const ticker of Object.keys(prices)) {
      const u = prices[ticker];
      const buf = buffersRef.current[ticker] ?? [];
      buf.push(u.price);
      if (buf.length > 60) buf.shift();
      buffersRef.current[ticker] = buf;
      touched = true;
    }
    if (touched) force((n) => n + 1);
  }, [prices]);

  return { current: buffersRef.current };
}
