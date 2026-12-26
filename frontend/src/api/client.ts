import type {
  AlertsResponse,
  AssistantAskResponse,
  AssistantStatusResponse,
  CategorizeRunResponse,
  CategorySummaryResponse,
  CategoryUpdateResponse,
  ColumnMapping,
  CsvImportResponse,
  CsvPreviewResponse,
  DemoLoadResponse,
  ForecastResponse,
  GoalItem,
  ImportBatch,
  InsightsResponse,
  PlannedItem,
  RecurringDetectResponse,
  RecurringListResponse,
  RecurringRule,
  Settings,
  SmartActionsResponse,
  SystemHealth,
  TransactionListResponse,
  WhatIfAdjustment,
  WhatIfResponse,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      // ignore non-JSON body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<SystemHealth>("/api/health"),

  getSettings: () => request<Settings>("/api/settings"),

  updateSettings: (payload: Partial<Settings>) =>
    request<Settings>("/api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  previewCsv: (file: File, headerRowIndex?: number) => {
    const fd = new FormData();
    fd.append("file", file);
    if (headerRowIndex !== undefined) {
      fd.append("header_row_index", String(headerRowIndex));
    }
    return request<CsvPreviewResponse>("/api/imports/preview", {
      method: "POST",
      body: fd,
    });
  },

  commitCsv: (file: File, mapping: ColumnMapping, asOfDate?: string) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("mapping_json", JSON.stringify(mapping));
    if (asOfDate) fd.append("as_of_date", asOfDate);
    return request<CsvImportResponse>("/api/imports/commit", {
      method: "POST",
      body: fd,
    });
  },

  listBatches: () => request<ImportBatch[]>("/api/imports/batches"),

  listTransactions: (params?: {
    limit?: number;
    offset?: number;
    search?: string;
    category?: string;
    needs_review?: boolean;
    is_refund_or_transfer?: boolean;
    category_source?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.limit) qs.set("limit", String(params.limit));
    if (params?.offset) qs.set("offset", String(params.offset));
    if (params?.search) qs.set("search", params.search);
    if (params?.category) qs.set("category", params.category);
    if (params?.needs_review !== undefined) qs.set("needs_review", String(params.needs_review));
    if (params?.is_refund_or_transfer !== undefined) {
      qs.set("is_refund_or_transfer", String(params.is_refund_or_transfer));
    }
    if (params?.category_source) qs.set("category_source", params.category_source);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<TransactionListResponse>(`/api/transactions${suffix}`);
  },

  categorySummary: () => request<CategorySummaryResponse>("/api/transactions/categories"),

  runCategorizer: () =>
    request<CategorizeRunResponse>("/api/transactions/categorize", { method: "POST" }),

  updateTransactionCategory: (txId: number, category: string) =>
    request<CategoryUpdateResponse>(`/api/transactions/${txId}/category`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ category }),
    }),

  listRecurring: () => request<RecurringListResponse>("/api/recurring"),

  detectRecurring: () =>
    request<RecurringDetectResponse>("/api/recurring/detect", { method: "POST" }),

  createRecurring: (payload: {
    label: string;
    direction: "income" | "expense";
    cadence: "weekly" | "biweekly" | "monthly" | "quarterly";
    typical_amount_paise: number;
    next_expected_date: string;
    category: string;
  }) =>
    request<RecurringRule>("/api/recurring", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  updateRecurring: (ruleId: number, payload: { status?: "detected" | "confirmed" | "dismissed" }) =>
    request<RecurringRule>(`/api/recurring/${ruleId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  deleteRecurring: (ruleId: number) =>
    request<{ deleted: number }>(`/api/recurring/${ruleId}`, { method: "DELETE" }),

  listPlannedItems: () => request<PlannedItem[]>("/api/planned-items"),

  createPlannedItem: (payload: Omit<PlannedItem, "id">) =>
    request<PlannedItem>("/api/planned-items", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  deletePlannedItem: (id: number) =>
    request<{ deleted: number }>(`/api/planned-items/${id}`, { method: "DELETE" }),

  listGoals: () => request<GoalItem[]>("/api/goals"),

  createGoal: (payload: Omit<GoalItem, "id">) =>
    request<GoalItem>("/api/goals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  deleteGoal: (id: number) =>
    request<{ deleted: number }>(`/api/goals/${id}`, { method: "DELETE" }),

  getForecast: (horizonDays = 30) =>
    request<ForecastResponse>(`/api/forecast?horizon_days=${horizonDays}`),

  getAlerts: (horizonDays = 30) =>
    request<AlertsResponse>(`/api/alerts?horizon_days=${horizonDays}`),

  simulateWhatIf: (payload: {
    scenario_name: string;
    horizon_days: number;
    adjustments: WhatIfAdjustment[];
  }) =>
    request<WhatIfResponse>("/api/whatif/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getInsights: (windowDays = 31) =>
    request<InsightsResponse>(`/api/insights?window_days=${windowDays}`),

  assistantStatus: () => request<AssistantStatusResponse>("/api/assistant/status"),

  assistantAsk: (question: string) =>
    request<AssistantAskResponse>("/api/assistant/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    }),

  getSmartActions: (horizonDays = 30) =>
    request<SmartActionsResponse>(`/api/actions?horizon_days=${horizonDays}`),

  loadDemo: (fixture: "synthetic_6m" | "deck_30day" = "synthetic_6m") =>
    request<DemoLoadResponse>("/api/demo/load", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fixture, wipe_existing: true }),
    }),

  wipeAllData: () =>
    request<{ deleted_counts: Record<string, number>; status: string }>("/api/data", {
      method: "DELETE",
    }),
};
