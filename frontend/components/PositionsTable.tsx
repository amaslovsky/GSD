'use client';

import type { Position } from '@/lib/types';

interface Props {
  positions: Position[];
}

function fmtNum(v: number): string {
  return v.toLocaleString('en-US', { maximumFractionDigits: 4 });
}

function fmtMoney(v: number): string {
  const sign = v < 0 ? '-' : '';
  return `${sign}$${Math.abs(v).toFixed(2)}`;
}

/** Center, below P&L: tabular view of positions. */
export function PositionsTable({ positions }: Props) {
  return (
    <section className="flex h-full flex-col bg-[#0d1117]">
      <div className="border-b border-gray-800 px-4 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-400">
          Positions
        </h2>
      </div>
      <div className="flex-1 overflow-auto">
        {positions.length === 0 ? (
          <div className="flex h-full items-center justify-center text-sm text-gray-500">
            No positions yet
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-gray-800 text-gray-500">
                <th className="px-3 py-2">Ticker</th>
                <th className="px-3 py-2 text-right">Qty</th>
                <th className="px-3 py-2 text-right">Avg Cost</th>
                <th className="px-3 py-2 text-right">Price</th>
                <th className="px-3 py-2 text-right">Unrealized P&amp;L</th>
                <th className="px-3 py-2 text-right">Change %</th>
              </tr>
            </thead>
            <tbody>
              {positions.map((p) => {
                const pnlPositive = p.unrealized_pnl >= 0;
                const cpPositive = p.change_percent >= 0;
                return (
                  <tr key={p.ticker} className="border-b border-gray-800">
                    <td className="px-3 py-2 font-bold text-white">{p.ticker}</td>
                    <td className="px-3 py-2 text-right tabular-nums text-gray-200">
                      {fmtNum(p.quantity)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-gray-300">
                      {fmtMoney(p.avg_cost)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-gray-200">
                      {fmtMoney(p.current_price)}
                    </td>
                    <td className={`px-3 py-2 text-right tabular-nums ${pnlPositive ? 'text-green-400' : 'text-red-400'}`}>
                      {fmtMoney(p.unrealized_pnl)}
                    </td>
                    <td className={`px-3 py-2 text-right tabular-nums ${cpPositive ? 'text-green-400' : 'text-red-400'}`}>
                      {p.change_percent > 0 ? '+' : ''}
                      {p.change_percent.toFixed(2)}%
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}
