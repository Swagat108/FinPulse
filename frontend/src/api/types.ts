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
