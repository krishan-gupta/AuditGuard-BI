import { useState } from 'react';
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
import type { TraceEvent } from '../types/api';

interface AgentTracePanelProps {
  events: TraceEvent[];
  totalLatencyMs: number;
  totalTokens: { prompt: number; completion: number };
  running: boolean;
}

function TraceCard({ event }: { event: TraceEvent }) {
  const [open, setOpen] = useState(
    event.status === 'rejected' || event.status === 'error',
  );
  const [copied, setCopied] = useState(false);

  const code =
    typeof event.payload?.python_code === 'string'
      ? event.payload.python_code
      : null;
  const traceback =
    typeof event.payload?.traceback === 'string' ? event.payload.traceback : null;
  const stdout =
    typeof event.payload?.stdout === 'string' ? event.payload.stdout : null;
  const traps = Array.isArray(event.payload?.triggered_traps)
    ? (event.payload.triggered_traps as string[])
    : [];
  const requiredCheck =
    typeof event.payload?.required_python_check === 'string'
      ? event.payload.required_python_check
      : null;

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
                  {event.latency_ms}ms
                </span>
              )}
            </div>
            <div className="font-semibold text-zinc-100 mt-0.5">{event.title}</div>
            <p className="text-[11px] text-zinc-300/90 mt-0.5 line-clamp-2">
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
        <div className="mt-2.5 pt-2.5 border-t border-white/10 space-y-2">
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
  const totalTok = totalTokens.prompt + totalTokens.completion;

  return (
    <aside className="w-full lg:w-[360px] xl:w-[390px] shrink-0 border-l border-zinc-800 bg-[#111114] flex flex-col h-full overflow-hidden">
      <div className="px-4 py-3 border-b border-zinc-800 flex items-center justify-between">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">
          <Activity className={`w-3.5 h-3.5 ${running ? 'text-cyan-400 animate-pulse' : 'text-emerald-400'}`} />
          <span>Live Agent Trace</span>
        </div>
        <span className="text-[11px] font-mono text-zinc-400">
          {events.length} steps
        </span>
      </div>

      <div className="flex-1 overflow-y-auto p-3.5 space-y-2.5">
        {events.length === 0 ? (
          <div className="text-center py-10 px-4 text-xs text-zinc-500">
            Agent execution steps, sandbox outputs, and Critic rejections will stream here live.
          </div>
        ) : (
          events.map((ev, idx) => <TraceCard key={`${ev.step_id}-${idx}`} event={ev} />)
        )}
      </div>

      <div className="px-4 py-2.5 border-t border-zinc-800 bg-zinc-950/60 flex items-center justify-between text-[11px] font-mono text-zinc-400">
        <span>Latency: {(totalLatencyMs / 1000).toFixed(2)}s</span>
        <span>Tokens: {totalTok.toLocaleString()}</span>
      </div>
    </aside>
  );
}
