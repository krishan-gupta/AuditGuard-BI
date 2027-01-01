import { Download, FileText, GitCompare, ShieldCheck } from 'lucide-react';
import type { HealthInfo } from '../../types/api';

interface HeaderBarProps {
  health: HealthInfo | null;
  compareMode: boolean;
  onToggleCompare: () => void;
  canExport: boolean;
  onExportMd: () => void;
  onExportPdf: () => void;
}

export function HeaderBar({
  health,
  compareMode,
  onToggleCompare,
  canExport,
  onExportMd,
  onExportPdf,
}: HeaderBarProps) {
  return (
    <header className="h-14 border-b border-zinc-800 bg-[#111114] px-4 flex items-center justify-between shrink-0">
      <div className="flex items-center gap-3">
        <div className="h-8 w-8 rounded-lg bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
          <ShieldCheck className="w-4 h-4" />
        </div>
        <div>
          <h1 className="text-sm font-semibold tracking-tight text-zinc-100 leading-none">
            Autonomous BI Guardrail
          </h1>
          <p className="text-[11px] text-zinc-400 mt-0.5">
            3-Agent Self-Verifying E-Commerce &amp; Ad-Spend Auditor
          </p>
        </div>

        {health && (
          <div className="hidden md:flex items-center gap-2 ml-4 px-2.5 py-1 rounded-full bg-zinc-900 border border-zinc-800 text-[11px] text-zinc-300">
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                health.api_key_configured ? 'bg-emerald-400' : 'bg-amber-400'
              }`}
            />
            <span className="text-zinc-400">{health.provider}:</span>
            <span className="font-mono text-zinc-200">{health.analyst_model}</span>
          </div>
        )}
      </div>

      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onToggleCompare}
          className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors cursor-pointer ${
            compareMode
              ? 'bg-cyan-500/15 border-cyan-500/40 text-cyan-300'
              : 'bg-zinc-900 border-zinc-800 text-zinc-300 hover:border-zinc-700'
          }`}
        >
          <GitCompare className="w-3.5 h-3.5" />
          <span>Compare vs. Naive LLM</span>
          <span
            className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
              compareMode ? 'bg-cyan-500/25 text-cyan-200' : 'bg-zinc-800 text-zinc-400'
            }`}
          >
            {compareMode ? 'ON' : 'OFF'}
          </span>
        </button>

        <button
          type="button"
          disabled={!canExport}
          onClick={onExportMd}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
            canExport
              ? 'bg-emerald-600/20 border-emerald-500/40 text-emerald-300 hover:bg-emerald-600/30 cursor-pointer'
              : 'bg-zinc-900 border-zinc-800 text-zinc-600 cursor-not-allowed'
          }`}
        >
          <Download className="w-3.5 h-3.5" />
          <span>Export .md</span>
        </button>

        <button
          type="button"
          disabled={!canExport}
          onClick={onExportPdf}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
            canExport
              ? 'bg-cyan-600/20 border-cyan-500/40 text-cyan-300 hover:bg-cyan-600/30 cursor-pointer'
              : 'bg-zinc-900 border-zinc-800 text-zinc-600 cursor-not-allowed'
          }`}
        >
          <FileText className="w-3.5 h-3.5" />
          <span>Export .pdf</span>
        </button>
      </div>
    </header>
  );
}
