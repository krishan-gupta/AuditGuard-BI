import { ArrowRight, GitCommit } from 'lucide-react';
import type { FinalReport, InitialSnapshot } from '../types/api';
import { cleanBulletText, formatMetricValue } from '../utils/format';
import { FormattedText } from './FormattedText';

interface VerificationDiffProps {
  initialSnapshot: InitialSnapshot;
  finalReport: FinalReport;
}

export function VerificationDiff({
  initialSnapshot,
  finalReport,
}: VerificationDiffProps) {
  const beforeMetrics = initialSnapshot.metrics || {};
  const afterMetrics = finalReport.metrics || {};
  const metricKeys = Array.from(
    new Set([...Object.keys(beforeMetrics), ...Object.keys(afterMetrics)]),
  ).slice(0, 6);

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

      {metricKeys.length > 0 && (
        <div className="px-4 pb-4">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500 mb-1.5">
            Metric Deltas
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {metricKeys.map((k) => (
              <div
                key={k}
                className="min-w-0 overflow-hidden p-2.5 rounded-lg bg-zinc-900/80 border border-zinc-800 text-[11px]"
              >
                <div className="font-mono text-zinc-400 truncate" title={k}>
                  {k}
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 font-mono text-xs min-w-0">
                  <span className="text-rose-300/80 break-all">
                    {formatMetricValue(beforeMetrics[k])}
                  </span>
                  <ArrowRight className="w-3 h-3 text-zinc-500 shrink-0" />
                  <span className="text-emerald-300 font-semibold break-all">
                    {formatMetricValue(afterMetrics[k])}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
