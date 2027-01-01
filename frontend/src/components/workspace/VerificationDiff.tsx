import { ArrowRight, GitCommit } from 'lucide-react';
import type { FinalReport, InitialSnapshot } from '../../types/api';
import { cleanBulletText, formatMetricValue } from '../../utils/format';
import { FormattedText } from '../common/FormattedText';

interface VerificationDiffProps {
  initialSnapshot: InitialSnapshot;
  finalReport: FinalReport;
}

interface MetricDeltaItem {
  key: string;
  kind: 'delta' | 'added' | 'removed';
  beforeVal: unknown;
  afterVal: unknown;
}

function buildMetricItems(
  beforeMetrics: Record<string, unknown>,
  afterMetrics: Record<string, unknown>,
  limit = 6,
): MetricDeltaItem[] {
  const beforeKeys = Object.keys(beforeMetrics);
  const afterKeys = Object.keys(afterMetrics);

  const sharedKeys = beforeKeys
    .filter((k) => Object.prototype.hasOwnProperty.call(afterMetrics, k))
    .sort((a, b) => {
      const aChanged = String(beforeMetrics[a]) !== String(afterMetrics[a]) ? 0 : 1;
      const bChanged = String(beforeMetrics[b]) !== String(afterMetrics[b]) ? 0 : 1;
      return aChanged - bChanged;
    });

  const afterOnly = afterKeys.filter(
    (k) => !Object.prototype.hasOwnProperty.call(beforeMetrics, k),
  );
  const beforeOnly = beforeKeys.filter(
    (k) => !Object.prototype.hasOwnProperty.call(afterMetrics, k),
  );

  const items: MetricDeltaItem[] = [];
  for (const k of sharedKeys.slice(0, limit)) {
    items.push({ key: k, kind: 'delta', beforeVal: beforeMetrics[k], afterVal: afterMetrics[k] });
  }

  const remaining = limit - items.length;
  if (remaining <= 0) return items;

  if (afterOnly.length > 0 && beforeOnly.length > 0) {
    const afterQuota = Math.min(afterOnly.length, Math.ceil(remaining / 2));
    const beforeQuota = Math.min(beforeOnly.length, remaining - afterQuota);
    const extraAfter = Math.min(
      afterOnly.length - afterQuota,
      remaining - afterQuota - beforeQuota,
    );
    for (const k of afterOnly.slice(0, afterQuota + extraAfter)) {
      items.push({ key: k, kind: 'added', beforeVal: undefined, afterVal: afterMetrics[k] });
    }
    for (const k of beforeOnly.slice(0, beforeQuota)) {
      items.push({ key: k, kind: 'removed', beforeVal: beforeMetrics[k], afterVal: undefined });
    }
  } else if (afterOnly.length > 0) {
    for (const k of afterOnly.slice(0, remaining)) {
      items.push({ key: k, kind: 'added', beforeVal: undefined, afterVal: afterMetrics[k] });
    }
  } else {
    for (const k of beforeOnly.slice(0, remaining)) {
      items.push({ key: k, kind: 'removed', beforeVal: beforeMetrics[k], afterVal: undefined });
    }
  }

  return items;
}

export function VerificationDiff({
  initialSnapshot,
  finalReport,
}: VerificationDiffProps) {
  const beforeMetrics = initialSnapshot.metrics || {};
  const afterMetrics = finalReport.metrics || {};
  const metricItems = buildMetricItems(beforeMetrics, afterMetrics, 6);
  const afterEmpty = Object.keys(afterMetrics).length === 0;

  return (
    <div className="bg-[#111114] border border-amber-500/30 rounded-xl overflow-hidden">
      <div className="px-4 py-2.5 bg-amber-500/10 border-b border-amber-500/20 flex items-center justify-between">
        <div className="flex items-center gap-2 text-xs font-semibold text-amber-300">
          <GitCommit className="w-4 h-4" />
          <span>Before vs. After Critic Catch</span>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {finalReport.traps_caught.map((trap) => (
            <span
              key={trap}
              className="px-1.5 py-0.5 rounded bg-rose-500/20 border border-rose-500/30 text-rose-300 font-mono text-[10px]"
            >
              {trap}
            </span>
          ))}
        </div>
      </div>

      <div className="p-4 grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="min-w-0 p-3 rounded-lg bg-rose-950/20 border border-rose-500/20 space-y-2 break-words">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-rose-300">
            Draft #1 (Before Critic)
          </div>
          <p className="text-xs font-medium text-zinc-200">
            <FormattedText text={initialSnapshot.headline} />
          </p>
          <ul className="space-y-1 text-[11px] text-zinc-400 list-disc pl-4">
            {initialSnapshot.insight
              .map(cleanBulletText)
              .filter(Boolean)
              .slice(0, 3)
              .map((item, i) => (
                <li key={i}>
                  <FormattedText text={item} />
                </li>
              ))}
          </ul>
        </div>

        <div className="min-w-0 p-3 rounded-lg bg-emerald-950/20 border border-emerald-500/25 space-y-2 break-words">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-emerald-300 flex items-center gap-1.5">
            <ArrowRight className="w-3 h-3" />
            <span>Verified Result (After Critic)</span>
          </div>
          <p className="text-xs font-medium text-zinc-100">
            <FormattedText text={finalReport.headline} />
          </p>
          <ul className="space-y-1 text-[11px] text-zinc-300 list-disc pl-4">
            {finalReport.insight
              .map(cleanBulletText)
              .filter(Boolean)
              .slice(0, 3)
              .map((item, i) => (
                <li key={i}>
                  <FormattedText text={item} />
                </li>
              ))}
          </ul>
        </div>
      </div>

      {metricItems.length > 0 && (
        <div className="px-4 pb-4">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500 mb-1.5">
            {afterEmpty ? 'Draft #1 Computed Metrics' : 'Metric Deltas'}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {metricItems.map((item) => (
              <div
                key={item.key}
                className="min-w-0 overflow-hidden p-2.5 rounded-lg bg-zinc-900/80 border border-zinc-800 text-[11px]"
              >
                <div className="flex items-center justify-between gap-2 min-w-0">
                  <span className="font-mono text-zinc-400 truncate" title={item.key}>
                    {item.key}
                  </span>
                  {item.kind === 'added' && (
                    <span className="px-1.5 py-0.2 rounded bg-emerald-500/15 text-emerald-300 text-[9px] font-semibold shrink-0">
                      VERIFIED
                    </span>
                  )}
                  {item.kind === 'removed' && (
                    <span className="px-1.5 py-0.2 rounded bg-rose-500/15 text-rose-300/90 text-[9px] font-semibold shrink-0">
                      DRAFT #1
                    </span>
                  )}
                </div>

                {item.kind === 'delta' ? (
                  <div className="mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 font-mono text-xs min-w-0">
                    <span className="text-rose-300/80 break-all">
                      {formatMetricValue(item.beforeVal)}
                    </span>
                    <ArrowRight className="w-3 h-3 text-zinc-500 shrink-0" />
                    <span className="text-emerald-300 font-semibold break-all">
                      {formatMetricValue(item.afterVal)}
                    </span>
                  </div>
                ) : item.kind === 'added' ? (
                  <div className="mt-1 font-mono text-xs text-emerald-300 font-semibold break-all">
                    {formatMetricValue(item.afterVal)}
                  </div>
                ) : (
                  <div className="mt-1 font-mono text-xs text-rose-300/85 break-all">
                    {formatMetricValue(item.beforeVal)}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
