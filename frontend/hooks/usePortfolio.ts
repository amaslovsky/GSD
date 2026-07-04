'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { PortfolioOut } from '@/lib/types';

/**
 * Poll /api/portfolio at the requested cadence. Returns null until the
 * first successful response.
 */
export function usePortfolio(refreshIntervalMs: number = 2000): PortfolioOut | null {
  const [portfolio, setPortfolio] = useState<PortfolioOut | null>(null);

  useEffect(() => {
    let cancelled = false;

    const refresh = async () => {
      try {
        const data = await api.getPortfolio();
        if (!cancelled) setPortfolio(data);
      } catch {
        // ignore transient errors; poll continues
      }
    };

    refresh();
    const id = setInterval(refresh, refreshIntervalMs);

    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [refreshIntervalMs]);

  return portfolio;
}
