import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  FileUp,
  History,
  Loader2,
  Save,
  Settings2,
} from "lucide-react";
import { api } from "../api/client";
import type {
  ColumnMapping,
  CsvImportResponse,
  CsvPreviewResponse,
  ImportBatch,
  Settings,
  Transaction,
} from "../api/types";
import { formatINR, paiseToRupeesInput, rupeesInputToPaise } from "../lib/money";

interface UploadPageProps {
  settings: Settings | null;
  refreshKey: number;
  onDataChanged: () => Promise<void>;
}

export function UploadPage({ settings, refreshKey, onDataChanged }: UploadPageProps) {
  // Profile / settings form state
  const [asOfDate, setAsOfDate] = useState(settings?.as_of_date ?? "2026-10-31");
  const [balanceInput, setBalanceInput] = useState(
    settings ? paiseToRupeesInput(settings.current_balance_paise) : "0"
  );
  const [safetyInput, setSafetyInput] = useState(
    settings ? paiseToRupeesInput(settings.safety_limit_paise) : "5000"
  );
  const [incomeInput, setIncomeInput] = useState(
    settings ? paiseToRupeesInput(settings.monthly_income_paise) : "0"
  );
  const [savingSettings, setSavingSettings] = useState(false);
  const [settingsMsg, setSettingsMsg] = useState<{ kind: "success" | "danger"; text: string } | null>(null);

  // CSV upload & mapping state
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<CsvPreviewResponse | null>(null);
  const [mapping, setMapping] = useState<ColumnMapping | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [importLoading, setImportLoading] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);
  const [importResult, setImportResult] = useState<CsvImportResponse | null>(null);

  // Batches & recent transactions
  const [batches, setBatches] = useState<ImportBatch[]>([]);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [txTotal, setTxTotal] = useState(0);
  const [search, setSearch] = useState("");
  const [loadingTables, setLoadingTables] = useState(false);

  useEffect(() => {
    if (!settings) return;
    setAsOfDate(settings.as_of_date);
    setBalanceInput(paiseToRupeesInput(settings.current_balance_paise));
    setSafetyInput(paiseToRupeesInput(settings.safety_limit_paise));
    setIncomeInput(paiseToRupeesInput(settings.monthly_income_paise));
  }, [settings]);

  useEffect(() => {
    let active = true;
    setLoadingTables(true);
    Promise.all([
      api.listBatches(),
      api.listTransactions({ limit: 25, search: search.trim() || undefined }),
    ])
      .then(([b, t]) => {
        if (!active) return;
        setBatches(b);
        setTransactions(t.items);
        setTxTotal(t.total);
      })
      .catch(() => {
        // top-level shell already surfaces API reachability errors
      })
      .finally(() => {
        if (active) setLoadingTables(false);
      });
    return () => {
      active = false;
    };
  }, [refreshKey, search]);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSettingsMsg(null);
    const bal = rupeesInputToPaise(balanceInput);
    const lim = rupeesInputToPaise(safetyInput);
    const inc = rupeesInputToPaise(incomeInput);
    if (bal === null || lim === null || inc === null || lim < 0 || inc < 0) {
      setSettingsMsg({ kind: "danger", text: "Please enter valid rupee amounts (safety limit & income ≥ 0)." });
      return;
    }
    setSavingSettings(true);
    try {
      await api.updateSettings({
        as_of_date: asOfDate,
        current_balance_paise: bal,
        safety_limit_paise: lim,
        monthly_income_paise: inc,
      });
      setSettingsMsg({ kind: "success", text: "Account settings saved to local SQLite." });
      await onDataChanged();
    } catch (err) {
      setSettingsMsg({
        kind: "danger",
        text: err instanceof Error ? err.message : "Failed to save settings.",
      });
    } finally {
      setSavingSettings(false);
    }
  };

  const handleFileChange = async (file: File | null) => {
    setSelectedFile(file);
    setImportResult(null);
    setImportError(null);
    if (!file) {
      setPreview(null);
      setMapping(null);
      return;
    }
    setPreviewLoading(true);
    try {
      const prev = await api.previewCsv(file);
      setPreview(prev);
      setMapping(prev.suggested_mapping);
    } catch (err) {
      setPreview(null);
      setMapping(null);
      setImportError(err instanceof Error ? err.message : "Could not preview CSV.");
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleHeaderRowChange = async (newIdx: number) => {
    if (!selectedFile || Number.isNaN(newIdx) || newIdx < 0) return;
    setPreviewLoading(true);
    setImportError(null);
    try {
      const prev = await api.previewCsv(selectedFile, newIdx);
      setPreview(prev);
      setMapping(prev.suggested_mapping);
    } catch (err) {
      setImportError(err instanceof Error ? err.message : "Could not re-read header row.");
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleCommitImport = async () => {
    if (!selectedFile || !mapping) return;
    setImportLoading(true);
    setImportError(null);
    try {
      const res = await api.commitCsv(selectedFile, mapping, asOfDate);
      setImportResult(res);
      await onDataChanged();
    } catch (err) {
      setImportError(err instanceof Error ? err.message : "Import failed.");
    } finally {
      setImportLoading(false);
    }
  };

  return (
    <div>
      {/* Account Baseline Settings */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <Settings2 size={20} />
              Account Baseline &amp; Safety Limit
            </h2>
            <p className="card-subtitle">
              All “today” checks use your explicit <code>as_of_date</code> — never the system clock. Monetary values are stored as integer paise.
            </p>
          </div>
          {settings && (
            <span className="badge badge-teal">
              Safety limit: {formatINR(settings.safety_limit_paise)}
            </span>
          )}
        </div>

        {settingsMsg && (
          <div className={`alert ${settingsMsg.kind === "success" ? "alert-success" : "alert-danger"}`}>
            <span>{settingsMsg.text}</span>
          </div>
        )}

        <form onSubmit={handleSaveSettings}>
          <div className="grid-4">
            <div className="field">
              <label htmlFor="as-of-date">As-of date (explicit “today”)</label>
              <input
                id="as-of-date"
                type="date"
                value={asOfDate}
                onChange={(e) => setAsOfDate(e.target.value)}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="current-balance">Current balance (₹)</label>
              <input
                id="current-balance"
                type="text"
                inputMode="decimal"
                value={balanceInput}
                onChange={(e) => setBalanceInput(e.target.value)}
              />
              <span className="field-hint">Example: 1250 or 45200.50</span>
            </div>
            <div className="field">
              <label htmlFor="safety-limit">Safety limit (₹)</label>
              <input
                id="safety-limit"
                type="text"
                inputMode="decimal"
                value={safetyInput}
                onChange={(e) => setSafetyInput(e.target.value)}
              />
              <span className="field-hint">Default: ₹5,000</span>
            </div>
            <div className="field">
              <label htmlFor="monthly-income">Typical monthly income (₹)</label>
              <input
                id="monthly-income"
                type="text"
                inputMode="decimal"
                value={incomeInput}
                onChange={(e) => setIncomeInput(e.target.value)}
              />
              <span className="field-hint">Optional baseline</span>
            </div>
          </div>
          <div style={{ marginTop: "1rem", display: "flex", justifyContent: "flex-end" }}>
            <button type="submit" className="btn btn-primary" disabled={savingSettings}>
              <Save size={16} />
              {savingSettings ? "Saving…" : "Save settings"}
            </button>
          </div>
        </form>
      </section>

      {/* CSV Upload & Column Mapper */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <FileUp size={20} />
              Upload Bank Statement CSV
            </h2>
            <p className="card-subtitle">
              Supports signed Amount or separate Debit/Credit columns, optional Balance, preamble lines, and duplicate removal.
            </p>
          </div>
        </div>

        <div className="upload-zone">
          <div>
            <strong>Choose a local CSV bank statement</strong>
            <div className="field-hint">
              Max 10 MB · Processed locally in Python · Transaction descriptions are never logged.
            </div>
            {selectedFile && (
              <div style={{ marginTop: "0.4rem" }}>
                <span className="badge badge-teal">{selectedFile.name}</span>
              </div>
            )}
          </div>
          <label className="btn btn-outline" htmlFor="csv-file-input">
            <FileUp size={16} />
            Select CSV file
            <input
              id="csv-file-input"
              type="file"
              accept=".csv,text/csv"
              style={{ display: "none" }}
              onChange={(e) => void handleFileChange(e.target.files?.[0] ?? null)}
            />
          </label>
        </div>

        {previewLoading && (
          <div className="alert alert-info" style={{ marginTop: "1rem" }}>
            <Loader2 size={18} className="spin" />
            <span>Reading CSV structure and suggesting column mapping…</span>
          </div>
        )}

        {importError && (
          <div className="alert alert-danger" style={{ marginTop: "1rem" }} role="alert">
            <AlertTriangle size={18} />
            <span>{importError}</span>
          </div>
        )}

        {preview && mapping && (
          <div style={{ marginTop: "1.25rem" }}>
            <div className="grid-4" style={{ marginBottom: "1rem" }}>
              <div className="kpi">
                <div className="kpi-label">Data rows detected</div>
                <div className="kpi-value">{preview.total_data_rows}</div>
              </div>
              <div className="kpi">
                <div className="kpi-label">Header row index</div>
                <div className="kpi-value">{preview.header_row_index}</div>
              </div>
              <div className="kpi">
                <div className="kpi-label">Encoding</div>
                <div className="kpi-value mono">{preview.encoding}</div>
              </div>
              <div className="kpi">
                <div className="kpi-label">Preamble skipped</div>
                <div className="kpi-value">{preview.preamble_rows_skipped}</div>
              </div>
            </div>

            <div className="grid-3" style={{ marginBottom: "1rem" }}>
              <div className="field">
                <label htmlFor="map-date">Date column</label>
                <select
                  id="map-date"
                  value={mapping.date_column}
                  onChange={(e) => setMapping({ ...mapping, date_column: e.target.value })}
                >
                  {preview.headers.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="map-desc">Description / narration column</label>
                <select
                  id="map-desc"
                  value={mapping.description_column}
                  onChange={(e) => setMapping({ ...mapping, description_column: e.target.value })}
                >
                  {preview.headers.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="map-mode">Amount format</label>
                <select
                  id="map-mode"
                  value={mapping.amount_mode}
                  onChange={(e) =>
                    setMapping({
                      ...mapping,
                      amount_mode: e.target.value as "signed" | "debit_credit",
                    })
                  }
                >
                  <option value="signed">Single signed Amount column</option>
                  <option value="debit_credit">Separate Debit &amp; Credit columns</option>
                </select>
              </div>

              {mapping.amount_mode === "signed" ? (
                <div className="field">
                  <label htmlFor="map-amount">Amount column</label>
                  <select
                    id="map-amount"
                    value={mapping.amount_column ?? ""}
                    onChange={(e) => setMapping({ ...mapping, amount_column: e.target.value || null })}
                  >
                    <option value="">Select…</option>
                    {preview.headers.map((h) => (
                      <option key={h} value={h}>
                        {h}
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <>
                  <div className="field">
                    <label htmlFor="map-debit">Debit / withdrawal column</label>
                    <select
                      id="map-debit"
                      value={mapping.debit_column ?? ""}
                      onChange={(e) => setMapping({ ...mapping, debit_column: e.target.value || null })}
                    >
                      <option value="">Select…</option>
                      {preview.headers.map((h) => (
                        <option key={h} value={h}>
                          {h}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="map-credit">Credit / deposit column</label>
                    <select
                      id="map-credit"
                      value={mapping.credit_column ?? ""}
                      onChange={(e) => setMapping({ ...mapping, credit_column: e.target.value || null })}
                    >
                      <option value="">Select…</option>
                      {preview.headers.map((h) => (
                        <option key={h} value={h}>
                          {h}
                        </option>
                      ))}
                    </select>
                  </div>
                </>
              )}

              <div className="field">
                <label htmlFor="map-balance">Balance column (optional)</label>
                <select
                  id="map-balance"
                  value={mapping.balance_column ?? ""}
                  onChange={(e) => setMapping({ ...mapping, balance_column: e.target.value || null })}
                >
                  <option value="">None</option>
                  {preview.headers.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </select>
              </div>

              <div className="field">
                <label htmlFor="map-header-idx">Header row index (0-based)</label>
                <input
                  id="map-header-idx"
                  type="number"
                  min={0}
                  value={mapping.header_row_index}
                  onChange={(e) => void handleHeaderRowChange(Number(e.target.value))}
                />
              </div>

              <div className="field">
                <label htmlFor="map-dayfirst">Date order</label>
                <select
                  id="map-dayfirst"
                  value={mapping.date_dayfirst ? "dmy" : "mdy"}
                  onChange={(e) => setMapping({ ...mapping, date_dayfirst: e.target.value === "dmy" })}
                >
                  <option value="dmy">Day first (DD/MM/YYYY — India)</option>
                  <option value="mdy">Month first (MM/DD/YYYY)</option>
                </select>
              </div>
            </div>

            <div className="table-wrap" style={{ marginBottom: "1rem" }}>
              <table>
                <thead>
                  <tr>
                    {preview.headers.map((h) => (
                      <th key={h}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.sample_rows.map((r, idx) => (
                    <tr key={idx}>
                      {r.map((cell, ci) => (
                        <td key={ci}>{cell}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={handleCommitImport}
                disabled={importLoading}
              >
                {importLoading ? (
                  <>
                    <Loader2 size={16} className="spin" /> Importing…
                  </>
                ) : (
                  <>
                    <CheckCircle2 size={16} /> Import statement ({preview.total_data_rows} rows)
                  </>
                )}
              </button>
            </div>
          </div>
        )}

        {importResult && (
          <div style={{ marginTop: "1.25rem" }}>
            <div className={`alert ${importResult.rejected_rows > 0 ? "alert-warning" : "alert-success"}`}>
              <CheckCircle2 size={18} />
              <div>
                <strong>Import complete ({importResult.filename}):</strong>{" "}
                {importResult.inserted_rows} inserted · {importResult.duplicate_rows} duplicates skipped ·{" "}
                {importResult.rejected_rows} rejected.
                {importResult.inferred_latest_balance_paise !== null && (
                  <span>
                    {" "}
                    Latest balance in statement: <strong>{formatINR(importResult.inferred_latest_balance_paise)}</strong>{" "}
                    ({importResult.inferred_latest_date}).
                  </span>
                )}
              </div>
            </div>

            {importResult.rejected_details.length > 0 && (
              <div>
                <h3 className="card-title" style={{ fontSize: "1rem", marginBottom: "0.5rem" }}>
                  <AlertTriangle size={16} color="var(--amber)" />
                  Rejected rows ({importResult.rejected_details.length})
                </h3>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Row #</th>
                        <th>Reason</th>
                        <th>Raw Preview</th>
                      </tr>
                    </thead>
                    <tbody>
                      {importResult.rejected_details.map((rj) => (
                        <tr key={rj.row_number}>
                          <td className="mono">{rj.row_number}</td>
                          <td>{rj.reason}</td>
                          <td className="mono" style={{ color: "var(--text-muted)" }}>
                            {rj.raw_preview}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Import History */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <History size={20} />
              Import History
            </h2>
          </div>
        </div>
        {batches.length === 0 ? (
          <div className="empty-state">
            No bank statements imported yet. Upload a CSV above or click <strong>Load demo data</strong>.
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Batch</th>
                  <th>File</th>
                  <th>As-of Date</th>
                  <th className="num">Total</th>
                  <th className="num">Inserted</th>
                  <th className="num">Duplicates</th>
                  <th className="num">Rejected</th>
                </tr>
              </thead>
              <tbody>
                {batches.map((b) => (
                  <tr key={b.id}>
                    <td className="mono">#{b.id}</td>
                    <td>{b.filename}</td>
                    <td className="mono">{b.imported_as_of_date}</td>
                    <td className="num">{b.total_rows}</td>
                    <td className="num">{b.inserted_rows}</td>
                    <td className="num">{b.duplicate_rows}</td>
                    <td className="num">{b.rejected_rows}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Imported Transactions Preview */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <Database size={20} />
              Imported Transactions ({txTotal})
            </h2>
            <p className="card-subtitle">
              Showing latest 25 rows. Categorisation &amp; anomaly flags arrive in Phases 2 and 5.
            </p>
          </div>
          <div className="field" style={{ minWidth: "240px" }}>
            <input
              type="search"
              placeholder="Search description or merchant…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>

        {loadingTables ? (
          <div className="empty-state">Loading transactions…</div>
        ) : transactions.length === 0 ? (
          <div className="empty-state">
            No transactions stored yet. Upload a CSV or click <strong>Load demo data</strong> to inspect 6+ months of synthetic data.
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Description</th>
                  <th>Normalized Merchant</th>
                  <th>Category</th>
                  <th className="num">Amount</th>
                  <th className="num">Balance After</th>
                </tr>
              </thead>
              <tbody>
                {transactions.map((tx) => (
                  <tr key={tx.id}>
                    <td className="mono">{tx.tx_date}</td>
                    <td>{tx.description}</td>
                    <td className="mono" style={{ color: "var(--text-muted)" }}>
                      {tx.merchant_norm}
                    </td>
                    <td>
                      <span className="badge">{tx.category}</span>
                    </td>
                    <td className={`num ${tx.amount_paise >= 0 ? "amount-credit" : "amount-debit"}`}>
                      {formatINR(tx.amount_paise, { showPaise: true, showPlus: true })}
                    </td>
                    <td className="num">
                      {tx.balance_after_paise !== null
                        ? formatINR(tx.balance_after_paise, { showPaise: true })
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
