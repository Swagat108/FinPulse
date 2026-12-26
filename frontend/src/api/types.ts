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
