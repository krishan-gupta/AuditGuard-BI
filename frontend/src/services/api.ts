import type {
  BaselineResult,
  DatasetSessionResponse,
  FinalStreamResult,
  HealthInfo,
  PresetInfo,
  TraceEvent,
} from '../types/api';

const API_BASE = '/api';

export async function fetchHealth(): Promise<HealthInfo> {
  const res = await fetch(`${API_BASE}/health`);
  if (!res.ok) throw new Error('Failed to fetch health status');
  return res.json();
}

export async function fetchPresets(): Promise<PresetInfo[]> {
  const res = await fetch(`${API_BASE}/presets`);
  if (!res.ok) throw new Error('Failed to load presets');
  return res.json();
}

export async function uploadDataset(
  file: File,
  maxUploadMb = 100,
): Promise<DatasetSessionResponse> {
  const form = new FormData();
  form.append('file', file);
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/datasets/upload`, {
      method: 'POST',
      body: form,
    });
  } catch {
    throw new Error(
      `Upload connection interrupted or timed out. Ensure the backend is running and file is under ${maxUploadMb}MB.`,
    );
  }
  if (!res.ok) {
    const err = await res
      .json()
      .catch(() => ({ detail: `Upload failed (HTTP ${res.status})` }));
    throw new Error(err.detail || `Upload failed (HTTP ${res.status})`);
  }
  return res.json();
}

export async function loadPresetDataset(presetId: string): Promise<DatasetSessionResponse> {
  const res = await fetch(`${API_BASE}/datasets/preset/${encodeURIComponent(presetId)}`, {
    method: 'POST',
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to load preset' }));
    throw new Error(err.detail || 'Failed to load preset');
  }
  return res.json();
}

export async function refreshSuggestedQuestions(
  sessionId: string,
  excludeQuestions: string[],
): Promise<string[]> {
  const res = await fetch(
    `${API_BASE}/datasets/${encodeURIComponent(sessionId)}/suggestions`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ exclude_questions: excludeQuestions }),
    },
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to refresh questions' }));
    throw new Error(err.detail || 'Failed to refresh questions');
  }
  const data = (await res.json()) as { suggested_queries?: string[] };
  return data.suggested_queries || [];
}

export interface StreamHandlers {
  onTraceStep: (event: TraceEvent) => void;
  onBaselineResult: (result: BaselineResult) => void;
  onFinalResult: (result: FinalStreamResult) => void;
  onDone: () => void;
  onError: (err: Error) => void;
}

export async function stopAnalysis(sessionId: string): Promise<void> {
  await fetch(`${API_BASE}/analyze/stop/${encodeURIComponent(sessionId)}`, {
    method: 'POST',
    keepalive: true,
  }).catch(() => {});
}

export async function runBaselineComparison(
  sessionId: string,
  query: string,
  signal?: AbortSignal,
): Promise<BaselineResult> {
  const res = await fetch(`${API_BASE}/analyze/baseline`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      session_id: sessionId,
      query,
      include_baseline: true,
    }),
    signal,
  });
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({ detail: 'Baseline comparison failed' }));
    throw new Error(errBody.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function streamAnalysis(
  sessionId: string,
  query: string,
  includeBaseline: boolean,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  let reader: ReadableStreamDefaultReader<Uint8Array> | null = null;
  const onAbort = () => {
    reader?.cancel().catch(() => {});
  };
  signal?.addEventListener('abort', onAbort, { once: true });

  try {
    const res = await fetch(`${API_BASE}/analyze/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: sessionId,
        query,
        include_baseline: includeBaseline,
      }),
      signal,
    });

    if (!res.ok || !res.body) {
      const errBody = await res.json().catch(() => ({ detail: 'Stream failed' }));
      throw new Error(errBody.detail || `HTTP ${res.status}`);
    }

    reader = res.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';

    while (true) {
      if (signal?.aborted) {
        await reader.cancel().catch(() => {});
        break;
      }
      const { value, done } = await reader.read();
      if (done || signal?.aborted) break;
      buffer += decoder.decode(value, { stream: true });

      const frames = buffer.split('\n\n');
      buffer = frames.pop() || '';

      for (const frame of frames) {
        if (signal?.aborted) break;
        if (!frame.trim()) continue;
        let eventName = 'message';
        const dataLines: string[] = [];

        for (const line of frame.split('\n')) {
          if (line.startsWith('event:')) {
            eventName = line.slice(6).trim();
          } else if (line.startsWith('data:')) {
            dataLines.push(line.slice(5).trim());
          }
        }

        if (dataLines.length === 0) continue;
        const parsed = JSON.parse(dataLines.join('\n'));

        if (eventName === 'trace_step') {
          handlers.onTraceStep(parsed as TraceEvent);
        } else if (eventName === 'baseline_result') {
          handlers.onBaselineResult(parsed as BaselineResult);
        } else if (eventName === 'final_result') {
          handlers.onFinalResult(parsed as FinalStreamResult);
        } else if (eventName === 'done') {
          handlers.onDone();
        }
      }
    }
  } catch (err) {
    if ((err as Error).name === 'AbortError' || signal?.aborted) {
      handlers.onDone();
      return;
    }
    handlers.onError(err as Error);
  } finally {
    signal?.removeEventListener('abort', onAbort);
  }
}

export async function exportAuditMarkdown(params: {
  session_id: string;
  query: string;
  profile: unknown;
  final_report: unknown;
  trace_events: TraceEvent[];
}): Promise<void> {
  const res = await fetch(`${API_BASE}/export/markdown`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error('Failed to export audit report');

  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `bi_audit_${params.session_id}.md`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function exportAuditPdf(params: {
  session_id: string;
  query: string;
  profile: unknown;
  final_report: unknown;
  trace_events: TraceEvent[];
}): Promise<void> {
  const res = await fetch(`${API_BASE}/export/pdf`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error('Failed to export PDF audit report');

  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `bi_audit_${params.session_id}.pdf`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
