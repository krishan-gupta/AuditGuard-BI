import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Play,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Square,
} from 'lucide-react';
import type {
  BaselineResult,
  DatasetSessionResponse,
  FinalReport,
  InitialSnapshot,
} from '../../types/api';
import { cleanBulletText } from '../../utils/format';
import { FormattedText } from '../common/FormattedText';
import { BaselineCompare } from './BaselineCompare';
import { ChartRenderer } from './ChartRenderer';
import { VerificationDiff } from './VerificationDiff';

interface WorkspacePanelProps {
  session: DatasetSessionResponse | null;
  query: string;
  onQueryChange: (q: string) => void;
  running: boolean;
  onRun: (customQuery?: string) => void;
  onStop: () => void;
  onRefreshSuggestions: () => void;
  refreshingSuggestions: boolean;
  finalReport: FinalReport | null;
  initialSnapshot: InitialSnapshot | null;
  baselineResult: BaselineResult | null;
  baselineLoading: boolean;
  compareMode: boolean;
  totalLatencyMs: number;
  errorMsg: string | null;
}

function StatusBanner({ report }: { report: FinalReport }) {
  const status = report.verification_status;
  if (status === 'verified_first_pass') {
    return (
      <div className="px-4 py-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-emerald-300">
          <CheckCircle2 className="w-4 h-4" />
          <span>Verified (1st Pass) — All 6 statistical &amp; business-logic checks passed</span>
        </div>
      </div>
    );
  }

  if (status === 'revised_after_critic') {
    return (
      <div className="px-4 py-2.5 rounded-xl bg-amber-500/10 border border-emerald-500/40 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-semibold text-emerald-300">
          <CheckCircle2 className="w-4 h-4 text-amber-400" />
          <span>Revised after Critic Catch — Verified Clean</span>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {report.traps_caught.map((t) => (
            <span
              key={t}
              className="px-2 py-0.5 rounded-full bg-amber-500/20 border border-amber-500/30 text-amber-200 font-mono text-[10px]"
            >
              {t}
            </span>
          ))}
        </div>
      </div>
    );
  }

  if (status === 'completed_with_caveats') {
    return (
      <div className="px-4 py-2.5 rounded-xl bg-amber-500/15 border border-amber-500/40 flex items-center gap-2 text-xs font-semibold text-amber-200">
        <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
        <span>Completed with Caveats — Max Critic iterations reached; review warnings below.</span>
      </div>
    );
  }

  if (status === 'out_of_scope') {
    return (
      <div className="px-4 py-2.5 rounded-xl bg-cyan-500/10 border border-cyan-500/30 flex items-center gap-2 text-xs font-semibold text-cyan-200">
        <AlertTriangle className="w-4 h-4 text-cyan-400 shrink-0" />
        <span>Out of Scope — Query does not match dataset columns; no quantitative audit run.</span>
      </div>
    );
  }

  return (
    <div className="px-4 py-2.5 rounded-xl bg-rose-500/15 border border-rose-500/40 flex items-center gap-2 text-xs font-semibold text-rose-200">
      <ShieldAlert className="w-4 h-4 text-rose-400 shrink-0" />
      <span>{report.status_label || 'Analysis Failed'}</span>
    </div>
  );
}

export function WorkspacePanel({
  session,
  query,
  onQueryChange,
  running,
  onRun,
  onStop,
  onRefreshSuggestions,
  refreshingSuggestions,
  finalReport,
  initialSnapshot,
  baselineResult,
  baselineLoading,
  compareMode,
  totalLatencyMs,
  errorMsg,
}: WorkspacePanelProps) {
  const showDiff =
    finalReport &&
    initialSnapshot &&
    (finalReport.traps_caught.length > 0 || initialSnapshot.headline !== finalReport.headline);

  return (
    <main className="flex-1 min-w-0 flex flex-col h-full overflow-hidden bg-[#09090b]">
      {/* Prompt Bar */}
      <div className="p-4 border-b border-zinc-800 bg-[#0d0d10] space-y-3">
        <div className="flex items-center gap-2">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!running && session && query.trim()) onRun();
            }}
            className="flex-1 flex items-center gap-2"
          >
            <input
              type="text"
              value={query}
              onChange={(e) => onQueryChange(e.target.value)}
              disabled={!session || running}
              placeholder={
                session
                  ? 'Ask a business question (e.g. Which non-UK country has the highest AOV?)'
                  : 'Load a dataset or preset on the left to begin...'
              }
              className="flex-1 bg-zinc-900 border border-zinc-800 rounded-xl px-4 py-2.5 text-sm text-zinc-100 placeholder:text-zinc-500 focus:outline-none focus:border-cyan-500 disabled:opacity-50"
            />
            {!running && (
              <button
                key="run-audit-btn"
                type="submit"
                disabled={!session || !query.trim()}
                className="px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:bg-zinc-800 disabled:text-zinc-500 text-white text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer disabled:cursor-not-allowed shrink-0"
              >
                <Play className="w-3.5 h-3.5 fill-current" />
                <span>Run Audit</span>
              </button>
            )}
          </form>

          {running && (
            <button
              key="stop-audit-btn"
              type="button"
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
                onStop();
              }}
              className="px-4 py-2.5 rounded-xl bg-rose-600/20 border border-rose-500/40 text-rose-300 text-xs font-semibold flex items-center gap-1.5 hover:bg-rose-600/30 cursor-pointer shrink-0"
            >
              <Square className="w-3.5 h-3.5 fill-current" />
              <span>Stop</span>
            </button>
          )}
        </div>

        {/* Suggested Tricky Questions */}
        {session && session.suggested_queries.length > 0 && (
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-[11px] text-zinc-500 flex items-center gap-1">
              <Sparkles className="w-3 h-3 text-cyan-400" />
              Try:
            </span>
            {session.suggested_queries.map((sq, idx) => (
              <button
                key={idx}
                type="button"
                disabled={running}
                onClick={() => {
                  onQueryChange(sq);
                  onRun(sq);
                }}
                className="text-left px-2.5 py-1 rounded-full bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-[11px] text-zinc-300 transition-colors cursor-pointer disabled:opacity-50"
              >
                {sq}
              </button>
            ))}
            <button
              type="button"
              disabled={running || refreshingSuggestions}
              onClick={onRefreshSuggestions}
              title="Generate fresh suggested questions"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-cyan-500/10 hover:bg-cyan-500/20 border border-cyan-500/30 text-[11px] font-medium text-cyan-300 transition-colors cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3 h-3 ${refreshingSuggestions ? 'animate-spin' : ''}`} />
              <span>{refreshingSuggestions ? 'Refreshing...' : 'More ideas'}</span>
            </button>
          </div>
        )}
      </div>

      {/* Results Area */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {errorMsg && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-200">
            {errorMsg}
          </div>
        )}

        {running && !finalReport && (
          <div className="p-8 rounded-xl border border-zinc-800 bg-[#111114] flex flex-col items-center justify-center gap-2 text-xs text-zinc-400">
            <Loader2 className="w-5 h-5 animate-spin text-cyan-400" />
            <span>
              {compareMode
                ? baselineResult
                  ? 'Running 3-Agent Guardrail pipeline... (Naive LLM comparison ready)'
                  : 'Running 3-Agent Guardrail pipeline + Naive LLM comparison... Watch the live trace on the right.'
                : 'Running 3-Agent Guardrail pipeline... Watch the live trace on the right.'}
            </span>
          </div>
        )}

        {!running && !finalReport && !errorMsg && (
          <div className="h-full min-h-[260px] flex flex-col items-center justify-center text-center px-6 text-zinc-500 space-y-2">
            <ShieldAlert className="w-8 h-8 text-zinc-700" />
            <p className="text-sm font-medium text-zinc-300">
              Ready to Audit Your Business Intelligence Queries
            </p>
            <p className="text-xs max-w-md">
              Select a preset or upload a CSV on the left, then click a suggested tricky question
              to watch the Analyst, Sandbox, and 6-Trap Critic verify the math in real time.
            </p>
          </div>
        )}

        {finalReport && (
          <>
            <StatusBanner report={finalReport} />

            {showDiff && initialSnapshot && (
              <VerificationDiff
                initialSnapshot={initialSnapshot}
                finalReport={finalReport}
              />
            )}

            <ChartRenderer
              chartSpec={finalReport.chart_spec}
              table={finalReport.table || []}
              statisticalTests={finalReport.statistical_tests || []}
            />

            {/* Verified Insight / Execution Diagnostics Card */}
            <div
              className={`bg-[#111114] rounded-xl p-4 space-y-3 border ${
                finalReport.verification_status === 'failed'
                  ? 'border-rose-500/30'
                  : 'border-zinc-800'
              }`}
            >
              <div
                className={`text-[11px] font-semibold uppercase tracking-wider ${
                  finalReport.verification_status === 'failed'
                    ? 'text-rose-400'
                    : finalReport.verification_status === 'out_of_scope'
                      ? 'text-cyan-400'
                      : 'text-emerald-400'
                }`}
              >
                {finalReport.verification_status === 'failed'
                  ? 'Execution Diagnostics (No Unverified Data Published)'
                  : finalReport.verification_status === 'out_of_scope'
                    ? 'Scope Assessment (No Matching Dataset Columns)'
                    : 'Verified Executive Insight'}
              </div>
              <h2 className="text-sm font-semibold text-zinc-100">
                <FormattedText text={finalReport.headline} />
              </h2>
              {finalReport.insight.length > 0 && (
                <ul className="space-y-1.5 text-xs text-zinc-300 list-disc pl-5">
                  {finalReport.insight
                    .map(cleanBulletText)
                    .filter((t) => t && !t.endsWith(':'))
                    .map((line, i) => (
                      <li key={i}>
                        <FormattedText text={line} />
                      </li>
                    ))}
                </ul>
              )}
              {finalReport.recommended_action && (
                <div
                  className={`p-3 rounded-lg border text-xs ${
                    finalReport.verification_status === 'failed'
                      ? 'bg-rose-500/10 border-rose-500/25 text-rose-200'
                      : 'bg-emerald-500/10 border-emerald-500/20 text-emerald-200'
                  }`}
                >
                  <span
                    className={`font-semibold ${
                      finalReport.verification_status === 'failed'
                        ? 'text-rose-300'
                        : 'text-emerald-300'
                    }`}
                  >
                    Recommended Action:{' '}
                  </span>
                  <FormattedText text={finalReport.recommended_action} />
                </div>
              )}
              {finalReport.remaining_critic_warning && (
                <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200 whitespace-pre-wrap">
                  {finalReport.remaining_critic_warning}
                </div>
              )}
            </div>

            {compareMode && !baselineResult && baselineLoading && (
              <div className="bg-[#111114] border border-cyan-500/30 rounded-xl p-4 flex items-center gap-3 text-xs text-cyan-200">
                <Loader2 className="w-4 h-4 animate-spin text-cyan-400 shrink-0" />
                <span>Running Naive Single-Prompt LLM comparison for side-by-side audit...</span>
              </div>
            )}

            {compareMode && baselineResult && (
              <BaselineCompare
                baseline={baselineResult}
                guardrail={finalReport}
                guardrailLatencyMs={totalLatencyMs}
              />
            )}
          </>
        )}
      </div>
    </main>
  );
}
