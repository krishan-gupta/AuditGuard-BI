import { useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { ChartSpec, StatisticalTest } from '../../types/api';

interface ChartRendererProps {
  chartSpec: ChartSpec | null;
  table: Record<string, unknown>[];
  statisticalTests: StatisticalTest[];
}

const SERIES_COLORS = ['#10b981', '#06b6d4', '#f59e0b', '#f43f5e', '#a855f7'];

function normalizeChartSpec(spec: ChartSpec | null): ChartSpec | null {
  if (!spec || !Array.isArray(spec.data) || spec.data.length === 0) return null;
  const firstRow = spec.data[0];
  const keys = Object.keys(firstRow);
  if (keys.length === 0) return null;

  const xKey =
    spec.x_key && keys.includes(spec.x_key)
      ? spec.x_key
      : keys.find((k) => typeof firstRow[k] === 'string') || keys[0];

  const validYKeys = (spec.y_keys || []).filter((k) => keys.includes(k));
  const yKeys =
    validYKeys.length > 0
      ? validYKeys
      : keys.filter((k) => k !== xKey && typeof firstRow[k] === 'number').slice(0, 3);

  if (yKeys.length === 0) return null;

  const normalizedData = spec.data.slice(0, 30).map((row) => {
    const out: Record<string, unknown> = { ...row };
    out[xKey] = row[xKey] === null || row[xKey] === undefined ? 'N/A' : String(row[xKey]);
    for (const yk of yKeys) {
      const num = Number(row[yk]);
      out[yk] = Number.isFinite(num) ? num : 0;
    }
    return out;
  });

  return {
    ...spec,
    x_key: xKey,
    y_keys: yKeys,
    data: normalizedData,
  };
}

export function ChartRenderer({
  chartSpec,
  table,
  statisticalTests,
}: ChartRendererProps) {
  const [tab, setTab] = useState<'chart' | 'table' | 'tests'>('chart');

  const normalizedSpec = normalizeChartSpec(chartSpec);
  const hasChart = Boolean(normalizedSpec);
  const tableCols = table.length > 0 ? Object.keys(table[0]) : [];

  return (
    <div className="bg-[#111114] border border-zinc-800 rounded-xl overflow-hidden">
      <div className="px-4 py-2.5 border-b border-zinc-800 flex items-center justify-between flex-wrap gap-2">
        <span className="text-xs font-semibold text-zinc-200">
          {chartSpec?.title || 'Computed Analytics'}
        </span>
        <div className="flex items-center gap-1 bg-zinc-900 p-0.5 rounded-lg border border-zinc-800">
          {(['chart', 'table', 'tests'] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTab(t)}
              className={`px-2.5 py-1 rounded-md text-[11px] font-medium transition-colors cursor-pointer ${
                tab === t
                  ? 'bg-zinc-800 text-zinc-100'
                  : 'text-zinc-400 hover:text-zinc-200'
              }`}
            >
              {t === 'chart'
                ? 'Chart View'
                : t === 'table'
                  ? `Table (${table.length})`
                  : `Stats Tests (${statisticalTests.length})`}
            </button>
          ))}
        </div>
      </div>

      <div className="p-4">
        {tab === 'chart' && (
          <>
            {!hasChart || !normalizedSpec ? (
              <div className="h-56 flex items-center justify-center text-xs text-zinc-500">
                No chart payload returned for this query. Switch to Table View to inspect computed rows.
              </div>
            ) : (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  {normalizedSpec.type === 'line' ? (
                    <LineChart data={normalizedSpec.data} margin={{ top: 12, right: 16, left: 12, bottom: 8 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                      <XAxis dataKey={normalizedSpec.x_key} stroke="#a1a1aa" fontSize={11} />
                      <YAxis stroke="#a1a1aa" fontSize={11} width={60} />
                      <Tooltip
                        cursor={{ stroke: '#52525b', strokeDasharray: '3 3' }}
                        contentStyle={{
                          backgroundColor: '#18181b',
                          borderColor: '#3f3f46',
                          borderRadius: '8px',
                          fontSize: '12px',
                          color: '#f4f4f5',
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: '11px' }} />
                      {normalizedSpec.y_keys.map((key, idx) => (
                        <Line
                          key={key}
                          type="monotone"
                          dataKey={key}
                          name={normalizedSpec.y_labels?.[key] || key}
                          stroke={SERIES_COLORS[idx % SERIES_COLORS.length]}
                          strokeWidth={2}
                          dot={false}
                          isAnimationActive={false}
                        />
                      ))}
                    </LineChart>
                  ) : normalizedSpec.type === 'scatter' ? (
                    <ScatterChart margin={{ top: 12, right: 16, left: 12, bottom: 8 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                      <XAxis
                        type="number"
                        dataKey={normalizedSpec.x_key}
                        name={normalizedSpec.x_key}
                        stroke="#a1a1aa"
                        fontSize={11}
                      />
                      <YAxis
                        type="number"
                        dataKey={normalizedSpec.y_keys[0]}
                        name={normalizedSpec.y_labels?.[normalizedSpec.y_keys[0]] || normalizedSpec.y_keys[0]}
                        stroke="#a1a1aa"
                        fontSize={11}
                        width={60}
                      />
                      <Tooltip
                        cursor={{ strokeDasharray: '3 3', stroke: '#52525b' }}
                        contentStyle={{
                          backgroundColor: '#18181b',
                          borderColor: '#3f3f46',
                          borderRadius: '8px',
                          fontSize: '12px',
                          color: '#f4f4f5',
                        }}
                      />
                      <Scatter
                        name={normalizedSpec.title}
                        data={normalizedSpec.data}
                        fill="#06b6d4"
                        isAnimationActive={false}
                      />
                    </ScatterChart>
                  ) : (
                    <BarChart data={normalizedSpec.data} margin={{ top: 12, right: 16, left: 12, bottom: 8 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                      <XAxis dataKey={normalizedSpec.x_key} stroke="#a1a1aa" fontSize={11} />
                      <YAxis stroke="#a1a1aa" fontSize={11} width={60} />
                      <Tooltip
                        cursor={{ fill: 'rgba(255, 255, 255, 0.06)' }}
                        contentStyle={{
                          backgroundColor: '#18181b',
                          borderColor: '#3f3f46',
                          borderRadius: '8px',
                          fontSize: '12px',
                          color: '#f4f4f5',
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: '11px' }} />
                      {normalizedSpec.y_keys.map((key, idx) => (
                        <Bar
                          key={key}
                          dataKey={key}
                          name={normalizedSpec.y_labels?.[key] || key}
                          fill={SERIES_COLORS[idx % SERIES_COLORS.length]}
                          radius={[4, 4, 0, 0]}
                          maxBarSize={64}
                          isAnimationActive={false}
                        />
                      ))}
                    </BarChart>
                  )}
                </ResponsiveContainer>
              </div>
            )}
          </>
        )}

        {tab === 'table' && (
          <div className="overflow-x-auto border border-zinc-800 rounded-lg max-h-72">
            {table.length === 0 ? (
              <div className="p-6 text-center text-xs text-zinc-500">No table rows returned.</div>
            ) : (
              <table className="w-full text-xs text-left whitespace-nowrap">
                <thead className="bg-zinc-900/90 text-zinc-400 sticky top-0">
                  <tr>
                    {tableCols.map((col) => (
                      <th key={col} className="px-3 py-2 font-mono font-medium">
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/70">
                  {table.map((row, idx) => (
                    <tr key={idx} className="hover:bg-zinc-900/50">
                      {tableCols.map((col) => (
                        <td key={col} className="px-3 py-1.5 font-mono text-zinc-200">
                          {row[col] === null || row[col] === undefined
                            ? '—'
                            : typeof row[col] === 'number'
                              ? Number.isInteger(row[col])
                                ? row[col]
                                : Number(row[col]).toFixed(3)
                              : String(row[col])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        {tab === 'tests' && (
          <div className="space-y-2">
            {statisticalTests.length === 0 ? (
              <div className="p-6 text-center text-xs text-zinc-500">
                No formal hypothesis tests recorded in this run.
              </div>
            ) : (
              statisticalTests.map((st, idx) => (
                <div
                  key={idx}
                  className="p-3 rounded-lg bg-zinc-900/70 border border-zinc-800 flex items-center justify-between gap-4 text-xs"
                >
                  <div>
                    <div className="font-semibold text-zinc-100">{st.test}</div>
                    {st.note && <div className="text-zinc-400 mt-0.5">{st.note}</div>}
                  </div>
                  <div className="text-right font-mono shrink-0">
                    {st.stat !== undefined && st.stat !== null && (
                      <div className="text-zinc-300">stat = {Number(st.stat).toFixed(4)}</div>
                    )}
                    {st.p_value !== undefined && st.p_value !== null && (
                      <div
                        className={
                          st.p_value < 0.05 ? 'text-emerald-400' : 'text-amber-400'
                        }
                      >
                        p = {Number(st.p_value).toExponential(2)}
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
}
