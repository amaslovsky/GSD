'use client';

import { useEffect, useRef, useState } from 'react';
import {
  ColorType,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type Time,
  type UTCTimestamp,
} from 'lightweight-charts';
import type { PriceUpdate } from '@/lib/types';

interface Props {
  ticker: string | null;
  prices: Record<string, PriceUpdate>;
}

/** Center top chart: price over time for the selected ticker. */
export function MainChart({ ticker, prices }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<'Area'> | null>(null);
  const [lastPrice, setLastPrice] = useState<number | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: '#0d1117' },
        textColor: '#9ca3af',
      },
      grid: {
        vertLines: { color: '#1f2937' },
        horzLines: { color: '#1f2937' },
      },
      timeScale: { borderColor: '#1f2937', timeVisible: true, secondsVisible: true },
      rightPriceScale: { borderColor: '#1f2937' },
      width: el.clientWidth,
      height: el.clientHeight,
    });
    chartRef.current = chart;

    const series = chart.addAreaSeries({
      lineColor: '#209dd7',
      topColor: 'rgba(32, 157, 215, 0.35)',
      bottomColor: 'rgba(32, 157, 215, 0.05)',
      lineWidth: 2,
    });
    seriesRef.current = series;

    const ro = new ResizeObserver(() => {
      chart.applyOptions({ width: el.clientWidth, height: el.clientHeight });
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
  }, []);

  useEffect(() => {
    const series = seriesRef.current;
    if (!series || !ticker) return;
    series.setData([]);
    setLastPrice(null);
  }, [ticker]);

  useEffect(() => {
    const series = seriesRef.current;
    if (!series || !ticker) return;
    const u = prices[ticker];
    if (!u) return;
    series.update({ time: u.timestamp as UTCTimestamp, value: u.price } as { time: Time; value: number });
    setLastPrice(u.price);
  }, [ticker, prices]);

  return (
    <section className="flex h-full flex-col border-b border-gray-800 bg-[#0d1117]">
      <div className="flex items-center justify-between border-b border-gray-800 px-4 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-400">
          Main Chart
        </h2>
        <div className="flex items-center gap-3">
          <span className="text-sm text-gray-500">{ticker ?? '—'}</span>
          <span className="text-base font-semibold tabular-nums text-white">
            {lastPrice === null ? '—' : `$${lastPrice.toFixed(2)}`}
          </span>
        </div>
      </div>
      <div ref={containerRef} className="flex-1" />
    </section>
  );
}
