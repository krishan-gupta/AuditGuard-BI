import { AlertCircle, ShieldCheck, Zap } from 'lucide-react';
import type { BaselineResult, FinalReport } from '../../types/api';
import { cleanBulletText, formatLatency } from '../../utils/format';
import { FormattedText } from '../common/FormattedText';

interface BaselineCompareProps {
  baseline: BaselineResult;
  guardrail: FinalReport;
  guardrailLatencyMs?: number;
}

export function BaselineCompare({
  baseline,
  guardrail,
  guardrailLatencyMs = 0,
}: BaselineCompareProps) {
  return (
    <div className="bg-[#111114] border border-cyan-500/30 rounded-xl overflow-hidden">
      <div className="px-4 py-2.5 bg-cyan-500/10 border-b border-cyan-500/20 flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-2 text-xs font-semibold text-cyan-300">
          <Zap className="w-4 h-4" />
          <span>Side-by-Side: Naive Single-Prompt LLM vs. 3-Agent Guardrail</span>
        </div>
        <div className="flex items-center gap-3 text-[11px] font-mono text-zinc-400">
          <span>Naive: {formatLatency(baseline.latency_ms)}</span>
          {guardrailLatencyMs > 0 && (
            <span>Guardrail: {formatLatency(guardrailLatencyMs)}</span>
          )}
        </div>
      </div>

      <div className="p-4 grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Naive Baseline */}
        <div className="p-3.5 rounded-xl bg-zinc-900/70 border border-rose-500/25 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-rose-300">
              <AlertCircle className="w-3.5 h-3.5" />
              Naive Single-Prompt LLM (Unguarded)
            </span>
            <span className="text-[10px] font-mono text-zinc-500">
              {baseline.tokens.prompt + baseline.tokens.completion} tok
            </span>
          </div>
          <p className="text-xs font-medium text-zinc-100">
            <FormattedText text={baseline.headline} />
          </p>
          <ul className="space-y-1 text-xs text-zinc-300 list-disc pl-4">
            {baseline.insight
              .map(cleanBulletText)
              .filter((t) => t && !t.endsWith(':'))
              .map((item, idx) => (
                <li key={idx}>
                  <FormattedText text={item} />
                </li>
              ))}
          </ul>
          {baseline.recommended_action && (
            <div className="pt-2 border-t border-zinc-800 text-[11px] text-zinc-400">
              <span className="font-semibold text-zinc-300">Action: </span>
              <FormattedText text={baseline.recommended_action} />
            </div>
          )}
        </div>

        {/* Guardrail */}
        <div
          className={`p-3.5 rounded-xl bg-zinc-900/70 space-y-2.5 border ${
            guardrail.verification_status === 'failed'
              ? 'border-amber-500/35'
              : 'border-emerald-500/30'
          }`}
        >
          <div className="flex items-center justify-between">
            <span
              className={`inline-flex items-center gap-1.5 text-xs font-semibold ${
                guardrail.verification_status === 'failed'
                  ? 'text-amber-300'
                  : 'text-emerald-300'
              }`}
            >
              {guardrail.verification_status === 'failed' ? (
                <AlertCircle className="w-3.5 h-3.5" />
              ) : (
                <ShieldCheck className="w-3.5 h-3.5" />
              )}
              Autonomous BI Guardrail ({guardrail.status_label})
            </span>
          </div>
          <p className="text-xs font-medium text-zinc-100">
            <FormattedText text={guardrail.headline} />
          </p>
          <ul className="space-y-1 text-xs text-zinc-300 list-disc pl-4">
            {guardrail.insight
              .map(cleanBulletText)
              .filter((t) => t && !t.endsWith(':'))
              .map((item, idx) => (
                <li key={idx}>
                  <FormattedText text={item} />
                </li>
              ))}
          </ul>
          {guardrail.recommended_action && (
            <div className="pt-2 border-t border-zinc-800 text-[11px] text-emerald-200/90">
              <span className="font-semibold text-emerald-300">Action: </span>
              <FormattedText text={guardrail.recommended_action} />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
