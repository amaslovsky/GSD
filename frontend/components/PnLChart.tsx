'use client';

import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { PortfolioSnapshot } from '@/lib/types';

interface Props {
  snapshots: PortfolioSnapshot[];
}

interface DataPoint {
  t: number;
  label: string;
  total_value: number;
}

/** Center, below heatmap: portfolio value over time. */
export function PnLChart({ snapshots }: Props) {
  const data: DataPoint[] = snapshots.map((s) => {
    const ms = Date.parse(s.recorded_at);
    return {
      t: Number.isFinite(ms) ? ms : 0,
      label: new Date(ms).toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      }),
      total_value: s.total_value,
    };
  });

  return (
    <section className="flex h-full flex-col border-b border-gray-800 bg-[#0d1117]">
      <div className="border-b border-gray-800 px-4 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-400">
          Portfolio Value Over Time
        </h2>
      </div>
      <div className="flex-1 p-2">
        {data.length === 0 ? (
          <div className="flex h-full items-center justify-center text-sm text-gray-500">
            Waiting for first snapshot...
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 10, right: 20, left: 10, bottom: 10 }}>
              <CartesianGrid stroke="#1f2937" />
              <XAxis dataKey="label" stroke="#6b7280" fontSize={11} tickLine={false} />
              <YAxis
                stroke="#6b7280"
                fontSize={11}
                tickLine={false}
                domain={['auto', 'auto']}
                tickFormatter={(v: number) => `$${v.toFixed(0)}`}
              />
              <Tooltip
                contentStyle={{ background: '#0d1117', border: '1px solid #1f2937' }}
                labelStyle={{ color: '#9ca3af' }}
                formatter={(value: number) => [`$${value.toFixed(2)}`, 'Total value']}
              />
              <Line type="monotone" dataKey="total_value" stroke="#ecad0a" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}
