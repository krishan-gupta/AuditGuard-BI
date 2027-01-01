import { X } from 'lucide-react';
import type { DatasetProfile } from '../../types/api';

interface DataPreviewModalProps {
  open: boolean;
  onClose: () => void;
  filename: string;
  profile: DatasetProfile;
  previewRows: Record<string, unknown>[];
}

export function DataPreviewModal({
  open,
  onClose,
  filename,
  profile,
  previewRows,
}: DataPreviewModalProps) {
  if (!open) return null;

  const colNames = profile.columns.map((c) => c.name);

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-[#111114] border border-zinc-800 rounded-xl w-full max-w-5xl max-h-[85vh] flex flex-col shadow-2xl">
        <div className="px-5 py-3.5 border-b border-zinc-800 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-zinc-100">
              Dataset Preview — <span className="font-mono text-cyan-400">{filename}</span>
            </h2>
            <p className="text-xs text-zinc-400 mt-0.5">
              Showing first {previewRows.length} of {profile.row_count.toLocaleString()} rows ×{' '}
              {profile.col_count} columns ({profile.encoding_used})
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-6">
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400 mb-2">
              Column Schema &amp; Profiler Roles
            </h3>
            <div className="border border-zinc-800 rounded-lg overflow-hidden">
              <table className="w-full text-xs text-left">
                <thead className="bg-zinc-900/80 text-zinc-400">
                  <tr>
                    <th className="px-3 py-2 font-medium">Column</th>
                    <th className="px-3 py-2 font-medium">Type</th>
                    <th className="px-3 py-2 font-medium">Role</th>
                    <th className="px-3 py-2 font-medium">Null %</th>
                    <th className="px-3 py-2 font-medium">Unique</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/70">
                  {profile.columns.map((col) => (
                    <tr key={col.name} className="hover:bg-zinc-900/40">
                      <td className="px-3 py-1.5 font-mono text-zinc-200">{col.name}</td>
                      <td className="px-3 py-1.5 text-zinc-400">{col.dtype}</td>
                      <td className="px-3 py-1.5">
                        {col.role ? (
                          <span className="px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 text-[10px]">
                            {col.role}
                          </span>
                        ) : (
                          <span className="text-zinc-600">—</span>
                        )}
                      </td>
                      <td className="px-3 py-1.5 text-zinc-300">{col.null_pct}%</td>
                      <td className="px-3 py-1.5 text-zinc-300">{col.unique_count.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400 mb-2">
              Sample Rows (First {previewRows.length})
            </h3>
            <div className="border border-zinc-800 rounded-lg overflow-x-auto">
              <table className="w-full text-xs text-left whitespace-nowrap">
                <thead className="bg-zinc-900/80 text-zinc-400">
                  <tr>
                    {colNames.map((name) => (
                      <th key={name} className="px-3 py-2 font-mono font-medium">
                        {name}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/70">
                  {previewRows.map((row, idx) => (
                    <tr key={idx} className="hover:bg-zinc-900/40">
                      {colNames.map((col) => (
                        <td key={col} className="px-3 py-1.5 text-zinc-300 font-mono">
                          {row[col] === null || row[col] === undefined ? (
                            <span className="text-zinc-600 italic">null</span>
                          ) : (
                            String(row[col])
                          )}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
