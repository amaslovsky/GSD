'use client';

import { Treemap } from 'recharts';
import type { Position } from '@/lib/types';

interface Props {
  positions: Position[];
}

interface Cell {
  name: string;
  size: number;
  pnl: number;
  fill: string;
}

interface TreemapRenderProps {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  name?: string;
  fill?: string;
}

function TreemapCell({ x = 0, y = 0, width = 0, height = 0, name = '', fill = '#209dd7' }: TreemapRenderProps) {
  if (width <= 0 || height <= 0) return null;
  return (
    <g>
      <rect x={x} y={y} width={width} height={height} fill={fill} stroke="#0d1117" />
      {width > 28 && height > 16 && (
        <text
          x={x + width / 2}
          y={y + height / 2}
          textAnchor="middle"
          dominantBaseline="middle"
          fill="#ffffff"
          fontSize={12}
          fontWeight="bold"
        >
          {name}
        </text>
      )}
    </g>
  );
}

/** Center middle: treemap of positions sized by weight, colored by P&L. */
export function PortfolioHeatmap({ positions }: Props) {
  const data: Cell[] = positions
    .filter((p) => p.market_value > 0)
    .map((p) => ({
      name: p.ticker,
      size: Math.max(p.market_value, 1),
      pnl: p.unrealized_pnl,
      fill: p.unrealized_pnl >= 0 ? '#15803d' : '#b91c1c',
    }));

  return (
    <section className="flex h-full flex-col border-b border-gray-800 bg-[#0d1117]">
      <div className="border-b border-gray-800 px-4 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-400">
          Portfolio Heatmap
        </h2>
      </div>
      <div className="flex-1 p-3">
        {data.length === 0 ? (
          <div className="flex h-full items-center justify-center text-sm text-gray-500">
            No positions yet
          </div>
        ) : (
          <Treemap
            data={data}
            dataKey="size"
            aspectRatio={4 / 3}
            stroke="#0d1117"
            content={<TreemapCell />}
          />
        )}
      </div>
    </section>
  );
}
