import type {
  ColumnMapping,
  CsvImportResponse,
  CsvPreviewResponse,
  DemoLoadResponse,
  ImportBatch,
  Settings,
  SystemHealth,
  TransactionListResponse,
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

  listTransactions: (params?: { limit?: number; offset?: number; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.limit) qs.set("limit", String(params.limit));
    if (params?.offset) qs.set("offset", String(params.offset));
    if (params?.search) qs.set("search", params.search);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<TransactionListResponse>(`/api/transactions${suffix}`);
  },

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
