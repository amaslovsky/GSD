'use client';

import { useEffect, useState } from 'react';
import type { PriceUpdate, SSEState, SSEStatus } from '@/lib/types';

/**
 * Subscribe to an SSE endpoint and maintain the latest price snapshot.
 * Native EventSource handles automatic reconnection; we track connection
 * health by counting consecutive errors.
 */
export function useSSE(url: string): SSEState {
  const [prices, setPrices] = useState<Record<string, PriceUpdate>>({});
  const [status, setStatus] = useState<SSEStatus>('connecting');

  useEffect(() => {
    let es: EventSource | null = null;
    let consecutiveErrors = 0;
    let cancelled = false;

    const connect = () => {
      if (cancelled) return;
      setStatus((cur) => (cur === 'connected' ? 'reconnecting' : 'connecting'));
      es = new EventSource(url);

      es.onopen = () => {
        if (cancelled) return;
        consecutiveErrors = 0;
        setStatus('connected');
      };

      es.onmessage = (ev) => {
        if (cancelled) return;
        consecutiveErrors = 0;
        try {
          const body = JSON.parse(ev.data) as Record<string, PriceUpdate>;
          setPrices((prev) => {
            const next: Record<string, PriceUpdate> = { ...prev };
            for (const ticker of Object.keys(body)) {
              next[ticker] = body[ticker];
            }
            return next;
          });
          setStatus('connected');
        } catch {
          // ignore malformed frames
        }
      };

      es.onerror = () => {
        if (cancelled) return;
        consecutiveErrors += 1;
        setStatus(consecutiveErrors >= 3 ? 'disconnected' : 'reconnecting');
      };
    };

    connect();

    return () => {
      cancelled = true;
      if (es) es.close();
    };
  }, [url]);

  return { prices, status };
}
