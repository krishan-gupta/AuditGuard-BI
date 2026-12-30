/** Format millisecond latency consistently in seconds across all UI panels. */
export function formatLatency(ms: number): string {
  if (!Number.isFinite(ms) || ms <= 0) return '0.00s';
  return `${(ms / 1000).toFixed(2)}s`;
}

/** Strip redundant leading bullet prefixes (-, *, •) from insight lines. */
export function cleanBulletText(text: string): string {
  return (text || '').replace(/^(?:[-*•]\s+)+/, '').trim();
}

/** Format numeric or scalar metric values cleanly without raw IEEE-754 float noise. */
export function formatMetricValue(val: unknown): string {
  if (val === null || val === undefined || val === '') return '—';
  if (typeof val === 'number') {
    if (!Number.isFinite(val)) return '—';
    if (Number.isInteger(val)) return val.toLocaleString();
    if (Math.abs(val) >= 100) {
      return val.toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      });
    }
    if (Math.abs(val) > 0 && Math.abs(val) < 0.0001) {
      return val.toExponential(2);
    }
    return Number(val.toFixed(4)).toString();
  }
  if (typeof val === 'object') {
    const s = JSON.stringify(val);
    return s.length > 48 ? `${s.slice(0, 45)}...` : s;
  }
  return String(val);
}
