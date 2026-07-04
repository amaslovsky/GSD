'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { Header } from '@/components/Header';
import { WatchlistPanel } from '@/components/WatchlistPanel';
import { MainChart } from '@/components/MainChart';
import { PortfolioHeatmap } from '@/components/PortfolioHeatmap';
import { PnLChart } from '@/components/PnLChart';
import { PositionsTable } from '@/components/PositionsTable';
import { TradeBar } from '@/components/TradeBar';
import { ChatPanel } from '@/components/ChatPanel';
import { useSSE } from '@/hooks/useSSE';
import { usePortfolio } from '@/hooks/usePortfolio';
import { api } from '@/lib/api';
import type { PortfolioSnapshot, WatchlistItem } from '@/lib/types';

export default function Home() {
  const { prices, status } = useSSE('/api/stream/prices');
  const portfolio = usePortfolio(2000);
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [history, setHistory] = useState<PortfolioSnapshot[]>([]);
  const [selectedTicker, setSelectedTicker] = useState<string | null>(null);

  const refreshWatchlist = useCallback(async () => {
    try {
      const w = await api.getWatchlist();
      setWatchlist(w.watchlist);
    } catch {
      // backend down or transient; ignore
    }
  }, []);

  const refreshHistory = useCallback(async () => {
    try {
      const h = await api.getHistory();
      setHistory(h.snapshots);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    refreshWatchlist();
  }, [refreshWatchlist]);

  useEffect(() => {
    refreshHistory();
    const id = setInterval(refreshHistory, 5000);
    return () => clearInterval(id);
  }, [refreshHistory]);

  // Pick the first watchlist ticker as default selection.
  useEffect(() => {
    if (!selectedTicker && watchlist.length > 0) {
      setSelectedTicker(watchlist[0].ticker);
    }
  }, [watchlist, selectedTicker]);

  const positions = useMemo(() => portfolio?.positions ?? [], [portfolio]);
  const tickersWithPrices = useMemo(() => {
    const set = new Set(Object.keys(prices));
    return set;
  }, [prices]);

  const onTradeExecuted = useCallback(async () => {
    refreshWatchlist();
    refreshHistory();
  }, [refreshWatchlist, refreshHistory]);

  void tickersWithPrices;

  return (
    <div className="grid h-screen grid-rows-[auto_1fr_auto] bg-[#0d1117] text-gray-200">
      <Header portfolio={portfolio} status={status} />
      <main className="grid min-h-0 grid-cols-[minmax(220px,1fr)_minmax(560px,2fr)_minmax(320px,1fr)]">
        <WatchlistPanel
          watchlist={watchlist}
          prices={prices}
          selectedTicker={selectedTicker}
          onSelect={setSelectedTicker}
        />
        <section className="grid min-h-0 grid-rows-[1.6fr_1.2fr_1fr_auto]">
          <MainChart ticker={selectedTicker} prices={prices} />
          <div className="grid min-h-0 grid-cols-2">
            <PortfolioHeatmap positions={positions} />
            <PnLChart snapshots={history} />
          </div>
          <PositionsTable positions={positions} />
        </section>
        <ChatPanel />
      </main>
      <TradeBar onTradeExecuted={onTradeExecuted} />
    </div>
  );
}
