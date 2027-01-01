import { useEffect, useRef, useState } from 'react';
import { DataPreviewModal } from './components/dataset/DataPreviewModal';
import { DatasetPanel } from './components/dataset/DatasetPanel';
import { HeaderBar } from './components/layout/HeaderBar';
import { AgentTracePanel } from './components/trace/AgentTracePanel';
import { WorkspacePanel } from './components/workspace/WorkspacePanel';
import {
  exportAuditMarkdown,
  exportAuditPdf,
  fetchHealth,
  fetchPresets,
  loadPresetDataset,
  refreshSuggestedQuestions,
  runBaselineComparison,
  stopAnalysis,
  streamAnalysis,
  uploadDataset,
} from './services/api';
import type {
  BaselineResult,
  DatasetSessionResponse,
  FinalReport,
  HealthInfo,
  InitialSnapshot,
  PresetInfo,
  TraceEvent,
} from './types/api';

export function App() {
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [presets, setPresets] = useState<PresetInfo[]>([]);
  const [session, setSession] = useState<DatasetSessionResponse | null>(null);
  const [loadingDataset, setLoadingDataset] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);

  const [query, setQuery] = useState('');
  const [compareMode, setCompareMode] = useState(false);
  const [running, setRunning] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [traceEvents, setTraceEvents] = useState<TraceEvent[]>([]);
  const [finalReport, setFinalReport] = useState<FinalReport | null>(null);
  const [initialSnapshot, setInitialSnapshot] = useState<InitialSnapshot | null>(null);
  const [baselineResult, setBaselineResult] = useState<BaselineResult | null>(null);
  const [baselineLoading, setBaselineLoading] = useState(false);
  const [refreshingSuggestions, setRefreshingSuggestions] = useState(false);
  const [totalLatencyMs, setTotalLatencyMs] = useState(0);
  const [totalTokens, setTotalTokens] = useState({ prompt: 0, completion: 0 });

  const abortRef = useRef<AbortController | null>(null);
  const baselineAbortRef = useRef<AbortController | null>(null);
  const activeRunIdRef = useRef(0);
  const activeQueryRef = useRef('');
  const baselineStartedForRunRef = useRef(false);

  useEffect(() => {
    let cancelled = false;
    let attempts = 0;

    const loadInitial = async () => {
      try {
        const [h, p] = await Promise.all([fetchHealth(), fetchPresets()]);
        if (!cancelled) {
          setHealth(h);
          setPresets(p);
        }
      } catch {
        attempts += 1;
        if (!cancelled && attempts < 10) {
          setTimeout(loadInitial, 2000);
        }
      }
    };

    loadInitial();
    return () => {
      cancelled = true;
    };
  }, []);

  const resetAnalysisState = (clearQuery = false) => {
    baselineAbortRef.current?.abort();
    baselineAbortRef.current = null;
    baselineStartedForRunRef.current = false;
    if (clearQuery) {
      activeQueryRef.current = '';
    }
    setTraceEvents([]);
    setFinalReport(null);
    setInitialSnapshot(null);
    setBaselineResult(null);
    setBaselineLoading(false);
    setTotalLatencyMs(0);
    setTotalTokens({ prompt: 0, completion: 0 });
    setErrorMsg(null);
  };

  const handleUploadFile = async (file: File) => {
    setLoadingDataset(true);
    setErrorMsg(null);
    try {
      const res = await uploadDataset(file, health?.max_upload_mb ?? 100);
      setSession(res);
      setQuery(res.suggested_queries[0] || '');
      resetAnalysisState(true);
    } catch (err) {
      setErrorMsg((err as Error).message);
    } finally {
      setLoadingDataset(false);
    }
  };

  const handleSelectPreset = async (presetId: string) => {
    setLoadingDataset(true);
    setErrorMsg(null);
    try {
      const res = await loadPresetDataset(presetId);
      setSession(res);
      setQuery(res.suggested_queries[0] || '');
      resetAnalysisState(true);
    } catch (err) {
      setErrorMsg((err as Error).message);
    } finally {
      setLoadingDataset(false);
    }
  };

  const triggerBaselineForActiveRun = (runId: number, activeQuery: string) => {
    if (!session || !activeQuery || baselineStartedForRunRef.current) return;
    baselineStartedForRunRef.current = true;
    baselineAbortRef.current?.abort();
    const controller = new AbortController();
    baselineAbortRef.current = controller;
    setBaselineLoading(true);

    runBaselineComparison(session.session_id, activeQuery, controller.signal)
      .then((res) => {
        if (activeRunIdRef.current !== runId) return;
        setBaselineResult(res);
      })
      .catch((err) => {
        if (activeRunIdRef.current !== runId || (err as Error).name === 'AbortError') return;
        setBaselineResult({
          success: false,
          headline: 'Baseline comparison failed.',
          insight: [(err as Error).message],
          recommended_action: '',
          code: '',
          metrics: {},
          table: [],
          chart_spec: null,
          latency_ms: 0,
          tokens: { prompt: 0, completion: 0 },
          error: (err as Error).message,
        });
      })
      .finally(() => {
        if (baselineAbortRef.current === controller) {
          baselineAbortRef.current = null;
        }
        if (activeRunIdRef.current === runId) {
          setBaselineLoading(false);
        }
      });
  };

  const handleToggleCompare = () => {
    const next = !compareMode;
    setCompareMode(next);
    if (
      next &&
      session &&
      activeQueryRef.current &&
      (running || finalReport !== null) &&
      !baselineResult &&
      !baselineStartedForRunRef.current
    ) {
      triggerBaselineForActiveRun(activeRunIdRef.current, activeQueryRef.current);
    }
  };

  const handleRun = (customQuery?: string) => {
    if (!session) return;
    const activeQuery = (customQuery ?? query).trim();
    if (!activeQuery) return;

    abortRef.current?.abort();
    const runId = ++activeRunIdRef.current;

    resetAnalysisState(false);
    activeQueryRef.current = activeQuery;
    baselineStartedForRunRef.current = compareMode;
    setBaselineLoading(compareMode);
    setRunning(true);
    const controller = new AbortController();
    abortRef.current = controller;

    streamAnalysis(
      session.session_id,
      activeQuery,
      compareMode,
      {
        onTraceStep: (ev) => {
          if (activeRunIdRef.current !== runId) return;
          setTraceEvents((prev) => [...prev, ev]);
          setTotalLatencyMs((prev) => prev + (ev.latency_ms || 0));
          setTotalTokens((prev) => ({
            prompt: prev.prompt + (ev.tokens?.prompt || 0),
            completion: prev.completion + (ev.tokens?.completion || 0),
          }));
        },
        onBaselineResult: (res) => {
          if (activeRunIdRef.current !== runId) return;
          setBaselineResult(res);
          setBaselineLoading(false);
        },
        onFinalResult: (res) => {
          if (activeRunIdRef.current !== runId) return;
          setFinalReport(res.final_report);
          setInitialSnapshot(res.initial_snapshot);
          setTotalLatencyMs(res.total_latency_ms);
          setTotalTokens(res.total_tokens);
        },
        onDone: () => {
          if (activeRunIdRef.current !== runId) return;
          setRunning(false);
          if (!baselineAbortRef.current) {
            setBaselineLoading(false);
          }
        },
        onError: (err) => {
          if (activeRunIdRef.current !== runId) return;
          setErrorMsg(err.message);
          setRunning(false);
          if (!baselineAbortRef.current) {
            setBaselineLoading(false);
          }
        },
      },
      controller.signal,
    );
  };

  const handleStop = () => {
    activeRunIdRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    baselineAbortRef.current?.abort();
    baselineAbortRef.current = null;
    baselineStartedForRunRef.current = false;
    setBaselineLoading(false);
    if (session) {
      stopAnalysis(session.session_id);
    }
    setRunning(false);
    setTraceEvents((prev) => [
      ...prev,
      {
        step_id: `stop-${Date.now()}`,
        node: 'finalize',
        status: 'warning',
        title: 'Stopped by User',
        summary: 'Analysis stream and backend pipeline halted.',
        payload: {},
        latency_ms: 0,
        tokens: { prompt: 0, completion: 0 },
      },
    ]);
  };

  const handleRefreshSuggestions = async () => {
    if (!session || refreshingSuggestions) return;
    setRefreshingSuggestions(true);
    try {
      const next = await refreshSuggestedQuestions(
        session.session_id,
        session.suggested_queries,
      );
      if (next.length > 0) {
        setSession((prev) =>
          prev && prev.session_id === session.session_id
            ? { ...prev, suggested_queries: next }
            : prev,
        );
      }
    } catch (err) {
      setErrorMsg((err as Error).message);
    } finally {
      setRefreshingSuggestions(false);
    }
  };

  const handleExportMd = async () => {
    if (!session || !finalReport) return;
    try {
      await exportAuditMarkdown({
        session_id: session.session_id,
        query,
        profile: session.profile,
        final_report: finalReport,
        trace_events: traceEvents,
      });
    } catch (err) {
      setErrorMsg((err as Error).message);
    }
  };

  const handleExportPdf = async () => {
    if (!session || !finalReport) return;
    try {
      await exportAuditPdf({
        session_id: session.session_id,
        query,
        profile: session.profile,
        final_report: finalReport,
        trace_events: traceEvents,
      });
    } catch (err) {
      setErrorMsg((err as Error).message);
    }
  };

  return (
    <div className="h-screen w-screen flex flex-col bg-[#09090b] text-zinc-100 overflow-hidden">
      <HeaderBar
        health={health}
        compareMode={compareMode}
        onToggleCompare={handleToggleCompare}
        canExport={Boolean(session && finalReport)}
        onExportMd={handleExportMd}
        onExportPdf={handleExportPdf}
      />

      <div className="flex-1 min-h-0 flex flex-col lg:flex-row overflow-hidden">
        <DatasetPanel
          presets={presets}
          session={session}
          loadingDataset={loadingDataset}
          maxUploadMb={health?.max_upload_mb ?? 100}
          onUploadFile={handleUploadFile}
          onSelectPreset={handleSelectPreset}
          onOpenPreview={() => setPreviewOpen(true)}
        />

        <WorkspacePanel
          session={session}
          query={query}
          onQueryChange={setQuery}
          running={running}
          onRun={handleRun}
          onStop={handleStop}
          onRefreshSuggestions={handleRefreshSuggestions}
          refreshingSuggestions={refreshingSuggestions}
          finalReport={finalReport}
          initialSnapshot={initialSnapshot}
          baselineResult={baselineResult}
          baselineLoading={baselineLoading}
          compareMode={compareMode}
          totalLatencyMs={totalLatencyMs}
          errorMsg={errorMsg}
        />

        <AgentTracePanel
          events={traceEvents}
          totalLatencyMs={totalLatencyMs}
          totalTokens={totalTokens}
          running={running}
        />
      </div>

      {session && (
        <DataPreviewModal
          open={previewOpen}
          onClose={() => setPreviewOpen(false)}
          filename={session.filename}
          profile={session.profile}
          previewRows={session.preview_rows}
        />
      )}
    </div>
  );
}

export default App;
