/** Format millisecond latency consistently in seconds across all UI panels. */
export function formatLatency(ms: number): string {
  if (!Number.isFinite(ms) || ms <= 0) return '0.00s';
  return `${(ms / 1000).toFixed(2)}s`;
}
