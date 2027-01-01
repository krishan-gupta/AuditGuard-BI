import { useState, type DragEvent } from 'react';
import {
  AlertOctagon,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Database,
  FileSpreadsheet,
  Info,
  Table2,
  Upload,
} from 'lucide-react';
import type { DatasetSessionResponse, HealthWarning, PresetInfo } from '../../types/api';

interface DatasetPanelProps {
  presets: PresetInfo[];
  session: DatasetSessionResponse | null;
  loadingDataset: boolean;
  maxUploadMb?: number;
  onUploadFile: (file: File) => void;
  onSelectPreset: (presetId: string) => void;
  onOpenPreview: () => void;
}

function WarningPill({ warning }: { warning: HealthWarning }) {
  const [expanded, setExpanded] = useState(false);

  const styles =
    warning.severity === 'critical'
      ? {
          wrap: 'bg-rose-500/10 border-rose-500/30 text-rose-200',
          icon: <AlertOctagon className="w-3.5 h-3.5 text-rose-400 shrink-0 mt-0.5" />,
          badge: 'bg-rose-500/20 text-rose-300',
        }
      : warning.severity === 'warning'
        ? {
            wrap: 'bg-amber-500/10 border-amber-500/30 text-amber-200',
            icon: <AlertTriangle className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />,
            badge: 'bg-amber-500/20 text-amber-300',
          }
        : {
            wrap: 'bg-cyan-500/10 border-cyan-500/25 text-cyan-100',
            icon: <Info className="w-3.5 h-3.5 text-cyan-400 shrink-0 mt-0.5" />,
            badge: 'bg-cyan-500/20 text-cyan-300',
          };

  return (
    <div className={`border rounded-lg p-2.5 text-xs transition-colors ${styles.wrap}`}>
      <button
        type="button"
        onClick={() => setExpanded((e) => !e)}
        className="w-full flex items-start justify-between gap-2 text-left cursor-pointer"
      >
        <div className="flex items-start gap-2 min-w-0">
          {styles.icon}
          <div className="min-w-0">
            <span className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-mono mb-1 ${styles.badge}`}>
              {warning.category}
            </span>
            <p className="font-medium leading-snug">{warning.title}</p>
          </div>
        </div>
        {expanded ? (
          <ChevronUp className="w-3.5 h-3.5 shrink-0 opacity-70" />
        ) : (
          <ChevronDown className="w-3.5 h-3.5 shrink-0 opacity-70" />
        )}
      </button>

      {expanded && (
        <div className="mt-2 pt-2 border-t border-white/10 text-[11px] opacity-90 space-y-1">
          <p>{warning.detail}</p>
          {warning.affected_columns.length > 0 && (
            <p className="font-mono text-[10px] opacity-80">
              Columns: {warning.affected_columns.join(', ')}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

export function DatasetPanel({
  presets,
  session,
  loadingDataset,
  maxUploadMb = 100,
  onUploadFile,
  onSelectPreset,
  onOpenPreview,
}: DatasetPanelProps) {
  const [dragging, setDragging] = useState(false);

  const handleDrop = (e: DragEvent<HTMLLabelElement>) => {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) onUploadFile(file);
  };

  return (
    <aside className="w-full lg:w-[300px] xl:w-[320px] shrink-0 border-r border-zinc-800 bg-[#111114] flex flex-col h-full overflow-hidden">
      <div className="p-4 border-b border-zinc-800 space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">
          <Database className="w-3.5 h-3.5 text-cyan-400" />
          <span>Dataset &amp; Profiler</span>
        </div>

        {/* Drag-and-drop CSV / Excel upload */}
        <label
          onDragOver={(e) => {
            e.preventDefault();
            if (!loadingDataset) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            if (loadingDataset) {
              e.preventDefault();
              return;
            }
            handleDrop(e);
          }}
          className={`flex flex-col items-center justify-center p-3.5 rounded-xl border border-dashed transition-colors ${
            loadingDataset
              ? 'border-cyan-500/40 bg-cyan-500/5 opacity-80 cursor-wait'
              : dragging
                ? 'border-cyan-400 bg-cyan-500/10 cursor-pointer'
                : 'border-zinc-700 bg-zinc-900/50 hover:border-zinc-600 cursor-pointer'
          }`}
        >
          <Upload className="w-4 h-4 text-zinc-400 mb-1.5" />
          <span className="text-xs font-medium text-zinc-200 text-center">
            {loadingDataset
              ? 'Uploading, parsing & profiling dataset...'
              : 'Drop CSV or Excel (.xlsx) to upload'}
          </span>
          <span className="text-[10px] text-zinc-500 mt-0.5">
            Max {maxUploadMb}MB • CSV, XLSX, XLS
          </span>
          <input
            type="file"
            accept=".csv,.xlsx,.xls"
            disabled={loadingDataset}
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onUploadFile(f);
              e.target.value = '';
            }}
          />
        </label>

        {/* Preset Selector */}
        <div>
          <label className="block text-[11px] font-medium text-zinc-400 mb-1.5">
            Load Demo Preset
          </label>
          <select
            disabled={loadingDataset}
            defaultValue=""
            onChange={(e) => {
              if (e.target.value) onSelectPreset(e.target.value);
            }}
            className="w-full bg-zinc-900 border border-zinc-800 rounded-lg px-2.5 py-2 text-xs text-zinc-200 focus:outline-none focus:border-cyan-500"
          >
            <option value="" disabled>
              Select a Trap or UCI preset...
            </option>
            {presets.map((p) => (
              <option key={p.preset_id} value={p.preset_id}>
                {p.name} ({p.row_count.toLocaleString()} rows)
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Dataset Summary + Health Pills */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {session ? (
          <>
            <div className="bg-zinc-900/70 border border-zinc-800 rounded-xl p-3 space-y-2.5">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <FileSpreadsheet className="w-4 h-4 text-emerald-400 shrink-0" />
                  <span className="text-xs font-mono font-medium text-zinc-100 truncate">
                    {session.filename}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="bg-zinc-950/70 rounded-lg py-1.5 px-1 border border-zinc-800/70">
                  <div className="text-xs font-semibold text-zinc-100">
                    {session.profile.row_count.toLocaleString()}
                  </div>
                  <div className="text-[10px] text-zinc-500">Rows</div>
                </div>
                <div className="bg-zinc-950/70 rounded-lg py-1.5 px-1 border border-zinc-800/70">
                  <div className="text-xs font-semibold text-zinc-100">
                    {session.profile.col_count}
                  </div>
                  <div className="text-[10px] text-zinc-500">Cols</div>
                </div>
                <div className="bg-zinc-950/70 rounded-lg py-1.5 px-1 border border-zinc-800/70">
                  <div className="text-xs font-semibold text-zinc-100">
                    {session.profile.duplicate_pct}%
                  </div>
                  <div className="text-[10px] text-zinc-500">Dupes</div>
                </div>
              </div>

              <button
                type="button"
                onClick={onOpenPreview}
                className="w-full flex items-center justify-center gap-1.5 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs font-medium text-zinc-200 transition-colors cursor-pointer"
              >
                <Table2 className="w-3.5 h-3.5" />
                <span>Preview Data &amp; Schema</span>
              </button>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
                  Agent 1 Health Pills
                </span>
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-zinc-800 text-zinc-300">
                  {session.profile.warnings.length}
                </span>
              </div>

              {session.profile.warnings.length === 0 ? (
                <p className="text-xs text-zinc-500 italic">
                  No major statistical warnings detected.
                </p>
              ) : (
                <div className="space-y-2">
                  {session.profile.warnings.map((w) => (
                    <WarningPill key={w.id} warning={w} />
                  ))}
                </div>
              )}
            </div>
          </>
        ) : (
          <div className="text-center py-8 px-2 text-xs text-zinc-500">
            Upload a CSV or select a demo preset above to run Agent 1 deterministic profiling.
          </div>
        )}
      </div>
    </aside>
  );
}
