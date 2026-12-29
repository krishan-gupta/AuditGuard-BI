import { useEffect, useRef, useState } from 'react';
import { AgentTracePanel } from './components/AgentTracePanel';
import { DataPreviewModal } from './components/DataPreviewModal';
import { DatasetPanel } from './components/DatasetPanel';
import { HeaderBar } from './components/HeaderBar';
import { WorkspacePanel } from './components/WorkspacePanel';
import {
  exportAuditMarkdown,
  exportAuditPdf,
  fetchHealth,
  fetchPresets,
  loadPresetDataset,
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
  const [totalLatencyMs, setTotalLatencyMs] = useState(0);
  const [totalTokens, setTotalTokens] = useState({ prompt: 0, completion: 0 });

  const abortRef = useRef<AbortController | null>(null);
  const activeRunIdRef = useRef(0);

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

  const resetAnalysisState = () => {
    setTraceEvents([]);
    setFinalReport(null);
    setInitialSnapshot(null);
    setBaselineResult(null);
    setTotalLatencyMs(0);
    setTotalTokens({ prompt: 0, completion: 0 });
    setErrorMsg(null);
  };

  const handleUploadFile = async (file: File) => {
    setLoadingDataset(true);
    setErrorMsg(null);
    try {
      const res = await uploadDataset(file);
      setSession(res);
      setQuery(res.suggested_queries[0] || '');
      resetAnalysisState();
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
      resetAnalysisState();
    } catch (err) {
      setErrorMsg((err as Error).message);
    } finally {
      setLoadingDataset(false);
    }
  };

  const handleRun = (customQuery?: string) => {
    if (!session) return;
    const activeQuery = (customQuery ?? query).trim();
    if (!activeQuery) return;

    abortRef.current?.abort();
    const runId = ++activeRunIdRef.current;

    resetAnalysisState();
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
        },
        onError: (err) => {
          if (activeRunIdRef.current !== runId) return;
          setErrorMsg(err.message);
          setRunning(false);
        },
      },
      controller.signal,
    );
  };

  const handleStop = () => {
    activeRunIdRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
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
        onToggleCompare={() => setCompareMode((c) => !c)}
        canExport={Boolean(session && finalReport)}
        onExportMd={handleExportMd}
        onExportPdf={handleExportPdf}
      />

      <div className="flex-1 min-h-0 flex flex-col lg:flex-row overflow-hidden">
        <DatasetPanel
          presets={presets}
          session={session}
          loadingDataset={loadingDataset}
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
          finalReport={finalReport}
          initialSnapshot={initialSnapshot}
          baselineResult={baselineResult}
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
