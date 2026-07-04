'use client';

import { ConnectionDot } from './ConnectionDot';
import type { PortfolioOut, SSEStatus } from '@/lib/types';

interface Props {
  portfolio: PortfolioOut | null;
  status: SSEStatus;
}

function fmtMoney(v: number | undefined): string {
  if (v === undefined || v === null || Number.isNaN(v)) return '$0.00';
  return v.toLocaleString('en-US', { style: 'currency', currency: 'USD' });
}

/** Top header: total portfolio value (large, center), cash + connection dot (right). */
export function Header({ portfolio, status }: Props) {
  return (
    <header className="flex items-center justify-between border-b border-gray-800 bg-[#0f1620] px-6 py-3">
      <div className="flex items-center gap-3">
        <span className="text-lg font-bold tracking-wide text-[#ecad0a]">FinAlly</span>
        <span className="text-xs uppercase text-gray-500">AI Trading Workstation</span>
      </div>
      <div className="flex flex-col items-center">
        <span className="text-xs uppercase tracking-wider text-gray-500">Total Value</span>
        <span className="text-2xl font-semibold text-white tabular-nums">
          {fmtMoney(portfolio?.total_value)}
        </span>
      </div>
      <div className="flex items-center gap-6">
        <div className="flex flex-col items-end">
          <span className="text-xs uppercase tracking-wider text-gray-500">Cash</span>
          <span className="text-sm tabular-nums text-gray-200">
            {fmtMoney(portfolio?.cash_balance)}
          </span>
        </div>
        <ConnectionDot status={status} />
      </div>
    </header>
  );
}
