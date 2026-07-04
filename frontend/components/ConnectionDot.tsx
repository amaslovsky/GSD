'use client';

import type { SSEStatus } from '@/lib/types';

interface Props {
  status: SSEStatus;
}

const COLOR: Record<SSEStatus, string> = {
  connecting: 'bg-yellow-400',
  connected: 'bg-green-400',
  reconnecting: 'bg-yellow-400',
  disconnected: 'bg-red-500',
};

/** Small colored circle showing SSE connection health. */
export function ConnectionDot({ status }: Props) {
  return (
    <span className="inline-flex items-center gap-2 text-xs uppercase tracking-wide text-gray-400">
      <span
        className={`inline-block h-2.5 w-2.5 rounded-full ${COLOR[status]} shadow`}
        aria-label={`SSE status: ${status}`}
      />
      <span>{status}</span>
    </span>
  );
}
