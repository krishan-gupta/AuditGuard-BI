import { useEffect, useState } from 'react';
import {
  Activity,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Code2,
  Copy,
  ShieldAlert,
  Terminal,
  XCircle,
} from 'lucide-react';
import type { TraceEvent } from '../../types/api';
import { formatLatency } from '../../utils/format';
import { FormattedText } from '../common/FormattedText';

interface AgentTracePanelProps {
  events: TraceEvent[];
  totalLatencyMs: number;
  totalTokens: { prompt: number; completion: number };
  running: boolean;
}

function TraceCard({
  event,
  forceExpanded,
}: {
  event: TraceEvent;
  forceExpanded: boolean | null;
}) {
  const [open, setOpen] = useState(
    event.status === 'rejected' || event.status === 'error' || event.node === 'critic',
  );
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (forceExpanded !== null) {
      setOpen(forceExpanded);
    }
  }, [forceExpanded]);

  const payload = event.payload || {};
  const code = typeof payload.python_code === 'string' ? payload.python_code : null;
  const traceback = typeof payload.traceback === 'string' ? payload.traceback : null;
  const stdout = typeof payload.stdout === 'string' ? payload.stdout : null;
  const traps = Array.isArray(payload.triggered_traps)
    ? (payload.triggered_traps as string[])
    : [];
  const checksPassed = Array.isArray(payload.audit_checks_passed)
    ? (payload.audit_checks_passed as string[])
    : [];
  const assumptions = Array.isArray(payload.assumptions)
    ? (payload.assumptions as string[])
    : [];
  const draftInsights = Array.isArray(payload.draft_insight)
    ? (payload.draft_insight as string[])
    : [];
  const caveats = Array.isArray(payload.caveats) ? (payload.caveats as string[]) : [];
  const metrics =
    payload.metrics && typeof payload.metrics === 'object'
      ? (payload.metrics as Record<string, unknown>)
      : null;
  const domainRoles =
    payload.domain_roles && typeof payload.domain_roles === 'object'
      ? (payload.domain_roles as Record<string, unknown>)
      : null;
  const requiredCheck =
    typeof payload.required_python_check === 'string'
      ? payload.required_python_check
      : null;
  const recommendedAction =
    typeof payload.recommended_action === 'string' ? payload.recommended_action : null;
  const tableRows =
    typeof payload.table_rows === 'number' ? payload.table_rows : null;
  const stepTokens = (event.tokens?.prompt || 0) + (event.tokens?.completion || 0);

  const badgeStyles =
    event.status === 'approved' || event.status === 'success'
      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
      : event.status === 'rejected' || event.status === 'error'
        ? 'border-rose-500/30 bg-rose-500/10 text-rose-300'
        : 'border-amber-500/30 bg-amber-500/10 text-amber-300';

  const Icon =
    event.status === 'approved' || event.status === 'success'
      ? CheckCircle2
      : event.status === 'rejected'
        ? ShieldAlert
        : event.status === 'error'
          ? XCircle
          : Terminal;

  const handleCopy = () => {
    if (!code) return;
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className={`border rounded-xl p-3 text-xs ${badgeStyles}`}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-start justify-between gap-2 text-left cursor-pointer"
      >
        <div className="flex items-start gap-2 min-w-0">
          <Icon className="w-4 h-4 shrink-0 mt-0.5" />
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-mono text-[10px] uppercase opacity-80">
                {event.node}
              </span>
              {event.latency_ms > 0 && (
                <span className="font-mono text-[10px] opacity-70">
                  {formatLatency(event.latency_ms)}
                </span>
              )}
              {stepTokens > 0 && (
                <span className="font-mono text-[10px] opacity-65">
                  • {stepTokens.toLocaleString()} tok
                </span>
              )}
              {tableRows !== null && (
                <span className="font-mono text-[10px] opacity-70">
                  • {tableRows} rows
                </span>
              )}
            </div>
            <div className="font-semibold text-zinc-100 mt-0.5">{event.title}</div>
            <p
              className={`text-[11px] text-zinc-300/90 mt-0.5 ${
                open ? '' : 'line-clamp-2'
              }`}
            >
              {event.summary}
            </p>
          </div>
        </div>
        {open ? (
          <ChevronUp className="w-3.5 h-3.5 shrink-0 opacity-70" />
        ) : (
          <ChevronDown className="w-3.5 h-3.5 shrink-0 opacity-70" />
        )}
      </button>

      {traps.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1">
          {traps.map((t) => (
            <span
              key={t}
              className="px-1.5 py-0.5 rounded bg-rose-500/25 border border-rose-500/40 text-rose-200 font-mono text-[10px]"
            >
              {t}
            </span>
          ))}
        </div>
      )}

      {open && (
        <div className="mt-2.5 pt-2.5 border-t border-white/10 space-y-2.5">
          {/* Profiler Domain Roles */}
          {domainRoles && (
            <div className="p-2 rounded-lg bg-zinc-950/70 border border-zinc-800 text-[11px] space-y-1">
              <div className="font-semibold text-zinc-300">Detected Schema Roles</div>
              <div className="flex flex-wrap gap-1.5 font-mono text-[10px]">
                {Object.entries(domainRoles)
                  .filter(([, v]) => v && (!Array.isArray(v) || v.length > 0))
                  .map(([k, v]) => (
                    <span
                      key={k}
                      className="px-1.5 py-0.5 rounded bg-zinc-900 border border-zinc-700 text-zinc-300"
                    >
                      {k}: {Array.isArray(v) ? v.join(', ') : String(v)}
                    </span>
                  ))}
              </div>
            </div>
          )}

          {/* Analyst Assumptions */}
          {assumptions.length > 0 && (
            <div className="p-2 rounded-lg bg-zinc-950/70 border border-zinc-800 text-[11px]">
              <div className="font-semibold text-zinc-300 mb-1">Assumptions &amp; Filters</div>
              <ul className="list-disc pl-4 space-y-0.5 text-zinc-400">
                {assumptions.map((a, i) => (
                  <li key={i}>{a}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Sandbox Computed Metrics */}
          {metrics && Object.keys(metrics).length > 0 && (
            <div className="p-2 rounded-lg bg-zinc-950/70 border border-zinc-800 text-[11px]">
              <div className="font-semibold text-zinc-300 mb-1">Computed Metrics</div>
              <div className="grid grid-cols-2 gap-1.5 font-mono text-[10px]">
                {Object.entries(metrics)
                  .slice(0, 8)
                  .map(([k, v]) => (
                    <div
                      key={k}
                      className="px-2 py-1 rounded bg-zinc-900/90 border border-zinc-800 truncate"
                      title={`${k}: ${JSON.stringify(v)}`}
                    >
                      <span className="text-zinc-400">{k}: </span>
                      <span className="text-emerald-300">
                        {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                      </span>
                    </div>
                  ))}
              </div>
            </div>
          )}

          {/* Analyst Insight Details */}
          {draftInsights.length > 0 && (
            <div className="p-2 rounded-lg bg-zinc-950/70 border border-zinc-800 text-[11px] space-y-1">
              <div className="font-semibold text-zinc-300">Synthesized Bullets</div>
              <ul className="list-disc pl-4 space-y-0.5 text-zinc-300">
                {draftInsights.map((b, i) => (
                  <li key={i}>
                    <FormattedText text={b} />
                  </li>
                ))}
              </ul>
              {recommendedAction && (
                <div className="pt-1 text-emerald-300">
                  <span className="font-semibold">Action: </span>
                  <FormattedText text={recommendedAction} />
                </div>
              )}
              {caveats.length > 0 && (
                <div className="pt-1 text-amber-300/90">
                  <span className="font-semibold">Caveats: </span>
                  {caveats.join('; ')}
                </div>
              )}
            </div>
          )}

          {/* Critic Passed Checks */}
          {checksPassed.length > 0 && (
            <div className="p-2 rounded-lg bg-zinc-950/70 border border-emerald-500/20 text-[11px]">
              <div className="font-semibold text-emerald-300 mb-1">
                6-Trap Audit Checks Verified
              </div>
              <div className="flex flex-wrap gap-1">
                {checksPassed.map((c) => (
                  <span
                    key={c}
                    className="px-1.5 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/30 text-emerald-200 font-mono text-[10px]"
                  >
                    {c}
                  </span>
                ))}
              </div>
            </div>
          )}

          {requiredCheck && (
            <div className="p-2 rounded-lg bg-zinc-950/80 border border-rose-500/20 text-[11px] text-rose-200">
              <span className="font-semibold">Required Fix: </span>
              {requiredCheck}
            </div>
          )}

          {code && (
            <div className="rounded-lg bg-zinc-950 border border-zinc-800 overflow-hidden">
              <div className="px-2.5 py-1.5 bg-zinc-900/90 border-b border-zinc-800 flex items-center justify-between text-[10px] text-zinc-400">
                <span className="flex items-center gap-1 font-mono">
                  <Code2 className="w-3 h-3" /> python
                </span>
                <button
                  type="button"
                  onClick={handleCopy}
                  className="flex items-center gap-1 hover:text-zinc-200 cursor-pointer"
                >
                  {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                  <span>{copied ? 'Copied' : 'Copy'}</span>
                </button>
              </div>
              <pre className="p-2.5 text-[11px] font-mono text-zinc-200 overflow-x-auto max-h-52">
                {code}
              </pre>
            </div>
          )}

          {traceback && (
            <pre className="p-2.5 rounded-lg bg-zinc-950 border border-rose-500/30 text-[11px] font-mono text-rose-300 overflow-x-auto max-h-40">
              {traceback}
            </pre>
          )}

          {stdout && (
            <pre className="p-2.5 rounded-lg bg-zinc-950 border border-zinc-800 text-[11px] font-mono text-zinc-300 overflow-x-auto max-h-32">
              {stdout}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}

export function AgentTracePanel({
  events,
  totalLatencyMs,
  totalTokens,
  running,
}: AgentTracePanelProps) {
  const [forceExpanded, setForceExpanded] = useState<boolean | null>(null);
  const totalTok = totalTokens.prompt + totalTokens.completion;

  return (
    <aside className="w-full lg:w-[360px] xl:w-[390px] shrink-0 border-l border-zinc-800 bg-[#111114] flex flex-col h-full overflow-hidden">
      <div className="px-4 py-3 border-b border-zinc-800 flex items-center justify-between">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">
          <Activity className={`w-3.5 h-3.5 ${running ? 'text-cyan-400 animate-pulse' : 'text-emerald-400'}`} />
          <span>Live Agent Trace</span>
        </div>
        <div className="flex items-center gap-2">
          {events.length > 0 && (
            <button
              type="button"
              onClick={() => setForceExpanded((prev) => (prev === true ? false : true))}
              className="text-[10px] px-2 py-0.5 rounded bg-zinc-900 border border-zinc-800 text-zinc-400 hover:text-zinc-200 cursor-pointer"
            >
              {forceExpanded ? 'Collapse All' : 'Expand All'}
            </button>
          )}
          <span className="text-[11px] font-mono text-zinc-400">
            {events.length} steps
          </span>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-3.5 space-y-2.5">
        {events.length === 0 ? (
          <div className="text-center py-10 px-4 text-xs text-zinc-500">
            Agent execution steps, sandbox outputs, and Critic rejections will stream here live.
          </div>
        ) : (
          events.map((ev, idx) => (
            <TraceCard
              key={`${ev.step_id}-${idx}`}
              event={ev}
              forceExpanded={forceExpanded}
            />
          ))
        )}
      </div>

      <div className="px-4 py-2.5 border-t border-zinc-800 bg-zinc-950/60 flex items-center justify-between text-[11px] font-mono text-zinc-400">
        <span>Latency: {formatLatency(totalLatencyMs)}</span>
        <span>Tokens: {totalTok.toLocaleString()}</span>
      </div>
    </aside>
  );
}
