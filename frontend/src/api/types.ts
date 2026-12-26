export interface SystemHealth {
  status: string;
  offline_mode: boolean;
  bind_host: string;
  transactions_count: number;
  as_of_date: string;
}

export interface Settings {
  as_of_date: string;
  current_balance_paise: number;
  safety_limit_paise: number;
  monthly_income_paise: number;
  currency: string;
}

export interface ColumnMapping {
  date_column: string;
  description_column: string;
  amount_mode: "signed" | "debit_credit";
  amount_column: string | null;
  debit_column: string | null;
  credit_column: string | null;
  balance_column: string | null;
  header_row_index: number;
  date_dayfirst: boolean;
}

export interface CsvPreviewResponse {
  filename: string;
  delimiter: string;
  encoding: string;
  header_row_index: number;
  headers: string[];
  sample_rows: string[][];
  total_data_rows: number;
  suggested_mapping: ColumnMapping;
  preamble_rows_skipped: number;
}

export interface RejectedRow {
  row_number: number;
  reason: string;
  raw_preview: string;
}

export interface CsvImportResponse {
  batch_id: number;
  filename: string;
  imported_as_of_date: string;
  total_rows: number;
  inserted_rows: number;
  duplicate_rows: number;
  rejected_rows: number;
  rejected_details: RejectedRow[];
  inferred_latest_date: string | null;
  inferred_latest_balance_paise: number | null;
}

export interface ImportBatch {
  id: number;
  filename: string;
  imported_as_of_date: string;
  total_rows: number;
  inserted_rows: number;
  duplicate_rows: number;
  rejected_rows: number;
}

export interface Transaction {
  id: number;
  tx_date: string;
  description: string;
  merchant_norm: string;
  amount_paise: number;
  balance_after_paise: number | null;
  tx_type: "debit" | "credit";
  category: string;
  category_source: "none" | "rule" | "ml" | "user";
  category_confidence: number | null;
  is_refund_or_transfer: boolean;
  is_recurring: boolean;
  needs_review: boolean;
}

export interface TransactionListResponse {
  total: number;
  items: Transaction[];
}

export interface DemoLoadResponse {
  fixture: string;
  as_of_date: string;
  inserted_rows: number;
  duplicate_rows: number;
  rejected_rows: number;
  current_balance_paise: number;
  safety_limit_paise: number;
  note: string;
}

export interface CategoryBreakdownItem {
  category: string;
  count: number;
  debit_paise: number;
  credit_paise: number;
}

export interface ModelRunInfo {
  model_name: string;
  ran_as_of_date: string;
  training_seconds: number;
  sample_count: number;
  metrics: Record<string, unknown>;
}

export interface CategorySummaryResponse {
  available_categories: string[];
  total_transactions: number;
  needs_review_count: number;
  user_corrected_count: number;
  rule_matched_count: number;
  ml_classified_count: number;
  refunds_transfers_count: number;
  confidence_threshold: number;
  by_category: CategoryBreakdownItem[];
  last_model_run: ModelRunInfo | null;
}

export interface CategorizeRunResponse {
  total_transactions: number;
  user_overridden: number;
  rule_matched: number;
  ml_classified: number;
  needs_review_count: number;
  refund_or_transfer_count: number;
  training_seconds: number;
  sample_count: number;
  model_trained: boolean;
}

export interface CategoryUpdateResponse {
  tx_id: number;
  merchant_norm: string;
  category: string;
  updated_transactions: number;
  training_seconds: number;
  needs_review_count: number;
  model_trained: boolean;
}

export interface RecurringRule {
  id: number;
  label: string;
  merchant_norm: string;
  direction: "income" | "expense";
  cadence: "weekly" | "biweekly" | "monthly" | "quarterly";
  typical_amount_paise: number;
  day_of_month: number | null;
  next_expected_date: string | null;
  status: "detected" | "confirmed" | "dismissed";
  is_manual: boolean;
  category: string;
  is_upcoming: boolean;
}

export interface RecurringListResponse {
  as_of_date: string;
  rules: RecurringRule[];
  active_monthly_income_paise: number;
  active_monthly_expense_paise: number;
  confirmed_count: number;
  detected_count: number;
  dismissed_count: number;
}

export interface RecurringDetectResponse {
  detected_new: number;
  updated_existing: number;
  preserved_user_rules: number;
  total_active_rules: number;
  linked_transactions: number;
}

export interface PlannedItem {
  id: number;
  label: string;
  item_date: string;
  amount_paise: number;
  item_type: "income" | "bill" | "planned_expense";
  category: string;
}

export interface GoalItem {
  id: number;
  name: string;
  target_amount_paise: number;
  current_saved_paise: number;
  target_date: string | null;
}

export interface ScheduledEvent {
  date: string;
  label: string;
  amount_paise: number;
  source: string;
  category: string;
  rule_id: number | null;
  is_essential: boolean;
}

export interface ForecastDay {
  day_index: number;
  date: string;
  opening_balance_paise: number;
  scheduled_income_paise: number;
  scheduled_payments_paise: number;
  variable_spend_paise: number;
  closing_balance_paise: number;
  lower_balance_paise: number;
  upper_balance_paise: number;
  events: ScheduledEvent[];
}

export interface ActualBalancePoint {
  date: string;
  actual_balance_paise: number;
}

export interface BacktestResponse {
  origin_count: number;
  test_horizon_days: number;
  history_days: number;
  holt_winters_mae_paise: number | null;
  holt_winters_rmse_paise: number | null;
  simple_average_mae_paise: number | null;
  simple_average_rmse_paise: number | null;
  winner: string;
  elapsed_seconds: number;
  note: string;
}

export interface ForecastResponse {
  as_of_date: string;
  start_date: string;
  horizon_days: number;
  opening_balance_paise: number;
  safety_limit_paise: number;
  method_used: string;
  fallback_reason: string | null;
  fit_seconds: number;
  variable_history_days: number;
  range_basis: string;
  daily_error_spread_paise: number;
  lowest_balance_paise: number;
  lowest_balance_date: string;
  ending_balance_paise: number;
  ending_lower_paise: number;
  ending_upper_paise: number;
  backtest: BacktestResponse | null;
  actual_history: ActualBalancePoint[];
  days: ForecastDay[];
}

export interface AlertDriver {
  label: string;
  date: string;
  amount_paise: number;
  source: string;
  category: string;
  is_essential: boolean;
}

export interface AlertItem {
  code: string;
  severity: "ok" | "range_warning" | "breach" | "negative";
  title: string;
  date: string;
  day_index: number;
  balance_paise: number;
  message: string;
}

export interface AlertsResponse {
  as_of_date: string;
  start_date: string;
  horizon_days: number;
  method_used: string;
  has_alert: boolean;
  severity: "ok" | "range_warning" | "breach" | "negative";
  safety_limit_paise: number;
  first_breach_date: string | null;
  first_breach_day_index: number | null;
  first_breach_balance_paise: number | null;
  first_range_breach_date: string | null;
  lowest_balance_paise: number;
  lowest_balance_date: string | null;
  lowest_balance_day_index: number | null;
  shortfall_below_limit_paise: number;
  drivers: AlertDriver[];
  summary_message: string;
  alerts: AlertItem[];
}

export interface WhatIfAdjustment {
  type:
    | "new_emi"
    | "income_change"
    | "spending_reduction"
    | "one_time_expense"
    | "move_payment"
    | "cancel_payment";
  label?: string;
  amount_paise?: number;
  delta_paise?: number;
  day_of_month?: number;
  tenure_months?: number;
  daily_reduction_paise?: number;
  total_reduction_paise?: number;
  start_day?: number;
  end_day?: number;
  date?: string;
  day_index?: number;
  rule_id?: number;
  new_date?: string;
  new_day_index?: number;
}

export interface WhatIfResponse {
  scenario_name: string;
  as_of_date: string;
  start_date: string;
  horizon_days: number;
  method_used: string;
  safety_limit_paise: number;
  mutated_database: boolean;
  applied_notes: string[];
  baseline_ending_balance_paise: number;
  scenario_ending_balance_paise: number;
  ending_delta_paise: number;
  baseline_lowest_balance_paise: number;
  scenario_lowest_balance_paise: number;
  lowest_delta_paise: number;
  baseline_alerts: {
    has_alert: boolean;
    severity: "ok" | "range_warning" | "breach" | "negative";
    first_breach_date: string | null;
    first_breach_day_index: number | null;
    lowest_balance_paise: number;
    summary_message: string;
  };
  scenario_alerts: {
    has_alert: boolean;
    severity: "ok" | "range_warning" | "breach" | "negative";
    first_breach_date: string | null;
    first_breach_day_index: number | null;
    lowest_balance_paise: number;
    summary_message: string;
  };
  baseline_days: ForecastDay[];
  scenario_days: ForecastDay[];
}

export interface AnomalyItem {
  tx_id: number;
  tx_date: string;
  description: string;
  merchant_norm: string;
  category: string;
  amount_paise: number;
  anomaly_score: number;
  ratio_to_category_median: number;
  ratio_to_overall_median: number;
  reason: string;
}

export interface AnomaliesResponse {
  as_of_date: string;
  model_used: string;
  sample_count: number;
  fit_seconds: number;
  flagged_count: number;
  flagged_tx_ids: number[];
  items: AnomalyItem[];
  note: string;
}

export interface HealthMetric {
  label: string;
  value_pct: number | null;
  status: string;
  formula_template: string;
  formula_evaluated: string;
  note: string;
}

export interface HealthIndicatorsResponse {
  as_of_date: string;
  window_start: string;
  window_end: string;
  window_days: number;
  total_income_paise: number;
  total_expenses_paise: number;
  net_savings_paise: number;
  total_emi_paise: number;
  savings_rate: HealthMetric;
  emi_to_income_ratio: HealthMetric;
  discretionary_breakdown: Array<{ category: string; amount_paise: number }>;
}

export interface InsightsResponse {
  health: HealthIndicatorsResponse;
  anomalies: AnomaliesResponse;
}

export interface AssistantStatusResponse {
  available: boolean;
  ollama_url: string;
  configured_model: string | null;
  installed_models: string[];
  approved_tools: string[];
  message: string;
}

export interface AssistantAskResponse {
  status: string;
  reply: string;
  tool_used: string | null;
  tool_args: Record<string, unknown> | null;
  tool_result: Record<string, unknown> | null;
  verification_status: string;
  blocked_numbers: string[];
  model_used: string | null;
}

export interface SmartActionItem {
  rank: number;
  id: string;
  title: string;
  description: string;
  adjustment: WhatIfAdjustment;
  baseline_lowest_balance_paise: number;
  revised_lowest_balance_paise: number;
  lowest_delta_paise: number;
  baseline_ending_balance_paise: number;
  revised_ending_balance_paise: number;
  ending_delta_paise: number;
  clears_alert: boolean;
  revised_alert_severity: string;
}

export interface SmartActionsResponse {
  as_of_date: string;
  horizon_days: number;
  shortfall_detected: boolean;
  shortfall_below_limit_paise: number;
  baseline_lowest_balance_paise: number;
  baseline_ending_balance_paise: number;
  top_discretionary_categories: Array<{ category: string; amount_paise: number }>;
  driving_payments: AlertDriver[];
  actions: SmartActionItem[];
  disclaimer: string;
  summary: string;
}
