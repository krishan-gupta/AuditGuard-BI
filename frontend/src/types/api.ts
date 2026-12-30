export interface HealthInfo {
  status: string;
  provider: string;
  analyst_model: string;
  critic_model: string;
  baseline_model: string;
  api_key_configured: boolean;
  max_upload_mb?: number;
}

export interface PresetInfo {
  preset_id: string;
  name: string;
  description: string;
  row_count: number;
  trap_focus: string;
  suggested_queries: string[];
}

export interface NumericStats {
  min: number | null;
  max: number | null;
  mean: number | null;
  median: number | null;
  std: number | null;
  q1: number | null;
  q3: number | null;
  iqr: number | null;
  outlier_count: number;
  negative_count: number;
  zero_count: number;
}

export interface SmallSampleInfo {
  tiny_segment_count: number;
  examples: { value: string; count: number }[];
}

export interface ColumnProfile {
  name: string;
  dtype: string;
  null_count: number;
  null_pct: number;
  unique_count: number;
  sample_values: unknown[];
  numeric_stats: NumericStats | null;
  small_sample_info: SmallSampleInfo | null;
  role: string | null;
}

export interface HealthWarning {
  id: string;
  severity: 'critical' | 'warning' | 'info';
  category: string;
  title: string;
  detail: string;
  affected_columns: string[];
}

export interface DomainRoles {
  invoice_col: string | null;
  quantity_col: string | null;
  price_or_revenue_col: string | null;
  customer_col: string | null;
  date_col: string | null;
  segment_cols: string[];
}

export interface DatasetProfile {
  row_count: number;
  col_count: number;
  duplicate_count: number;
  duplicate_pct: number;
  columns: ColumnProfile[];
  domain_roles: DomainRoles;
  warnings: HealthWarning[];
  encoding_used: string;
}

export interface DatasetSessionResponse {
  session_id: string;
  filename: string;
  profile: DatasetProfile;
  preview_rows: Record<string, unknown>[];
  suggested_queries: string[];
}

export interface ChartSpec {
  type: 'bar' | 'grouped_bar' | 'line' | 'scatter';
  title: string;
  x_key: string;
  y_keys: string[];
  y_labels?: Record<string, string>;
  data: Record<string, unknown>[];
}

export interface StatisticalTest {
  test: string;
  stat?: number | null;
  p_value?: number | null;
  note?: string;
}

export interface TraceEvent {
  step_id: string;
  node: 'profiler' | 'analyst_code' | 'sandbox' | 'analyst_insight' | 'critic' | 'finalize' | string;
  status: 'running' | 'success' | 'warning' | 'rejected' | 'approved' | 'error' | string;
  title: string;
  summary: string;
  payload: Record<string, unknown>;
  latency_ms: number;
  tokens: { prompt: number; completion: number };
  timestamp?: string;
}

export interface InitialSnapshot {
  headline: string;
  insight: string[];
  recommended_action: string;
  metrics: Record<string, unknown>;
  code: string;
}

export interface FinalReport {
  verification_status: 'verified_first_pass' | 'revised_after_critic' | 'completed_with_caveats' | 'failed' | string;
  status_label: string;
  headline: string;
  insight: string[];
  recommended_action: string;
  caveats: string[];
  metrics: Record<string, unknown>;
  table: Record<string, unknown>[];
  statistical_tests: StatisticalTest[];
  chart_spec: ChartSpec | null;
  final_code: string;
  traps_caught: string[];
  audit_checks_passed: string[];
  remaining_critic_warning?: string;
  exec_retries_used?: number;
  critic_iterations?: number;
}

export interface BaselineResult {
  success: boolean;
  headline: string;
  insight: string[];
  recommended_action?: string;
  code: string;
  metrics: Record<string, unknown>;
  table: Record<string, unknown>[];
  chart_spec: ChartSpec | null;
  latency_ms: number;
  tokens: { prompt: number; completion: number };
  error?: string | null;
}

export interface FinalStreamResult {
  verification_status: string;
  traps_caught: string[];
  initial_snapshot: InitialSnapshot | null;
  final_report: FinalReport | null;
  total_latency_ms: number;
  total_tokens: { prompt: number; completion: number };
}
