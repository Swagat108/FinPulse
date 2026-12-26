import { useCallback, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Loader2, RefreshCw, Tags } from "lucide-react";
import { api } from "../api/client";
import type { AnomalyItem, CategorySummaryResponse, Transaction } from "../api/types";
import { formatINR } from "../lib/money";

interface TransactionsPageProps {
  refreshKey: number;
  onDataChanged: () => Promise<void>;
}

type FilterView = "all" | "review" | "unusual" | "refund_transfer" | "user";

export function TransactionsPage({ refreshKey, onDataChanged }: TransactionsPageProps) {
  const [summary, setSummary] = useState<CategorySummaryResponse | null>(null);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [anomalyMap, setAnomalyMap] = useState<Map<number, AnomalyItem>>(new Map());
  const [total, setTotal] = useState(0);
  const [view, setView] = useState<FilterView>("all");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [retraining, setRetraining] = useState(false);
  const [feedback, setFeedback] = useState<{ kind: "success" | "danger"; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sum, list, ins] = await Promise.all([
        api.categorySummary(),
        api.listTransactions({
          limit: 500,
          search: search.trim() || undefined,
          category: categoryFilter || undefined,
          needs_review: view === "review" ? true : undefined,
          is_refund_or_transfer: view === "refund_transfer" ? true : undefined,
          category_source: view === "user" ? "user" : undefined,
        }),
        api.getInsights(31),
      ]);
      const aMap = new Map<number, AnomalyItem>();
      for (const a of ins.anomalies.items) aMap.set(a.tx_id, a);
      setAnomalyMap(aMap);
      setSummary(sum);
      const filteredItems =
        view === "unusual" ? list.items.filter((tx) => aMap.has(tx.id)) : list.items;
      setTransactions(filteredItems);
      setTotal(view === "unusual" ? filteredItems.length : list.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load transactions.");
    } finally {
      setLoading(false);
    }
  }, [search, categoryFilter, view]);

  useEffect(() => {
    void loadData();
  }, [loadData, refreshKey]);

  const handleCorrectCategory = async (tx: Transaction, newCategory: string) => {
    if (newCategory === tx.category) return;
    setBusyId(tx.id);
    setFeedback(null);
    try {
      const res = await api.updateTransactionCategory(tx.id, newCategory);
      setFeedback({
        kind: "success",
        text: `Updated ${res.updated_transactions} transaction(s) for "${res.merchant_norm}" to ${res.category} and retrained TF-IDF + LogReg in ${(res.training_seconds * 1000).toFixed(1)} ms.`,
      });
      await loadData();
      await onDataChanged();
    } catch (err) {
      setFeedback({
        kind: "danger",
        text: err instanceof Error ? err.message : "Failed to save category correction.",
      });
    } finally {
      setBusyId(null);
    }
  };

  const handleRecategorize = async () => {
    setRetraining(true);
    setFeedback(null);
    try {
      const res = await api.runCategorizer();
      setFeedback({
        kind: "success",
        text: `Re-ran rules (${res.rule_matched}) + ML (${res.ml_classified}) in ${(res.training_seconds * 1000).toFixed(1)} ms. ${res.needs_review_count} item(s) need review.`,
      });
      await loadData();
    } catch (err) {
      setFeedback({
        kind: "danger",
        text: err instanceof Error ? err.message : "Failed to run categoriser.",
      });
    } finally {
      setRetraining(false);
    }
  };

  const sourceBadge = (source: Transaction["category_source"]) => {
    if (source === "user") return <span className="badge badge-teal">user</span>;
    if (source === "rule") return <span className="badge">rule</span>;
    if (source === "ml") return <span className="badge badge-amber">ML</span>;
    return <span className="badge">none</span>;
  };

  return (
    <div>
      {summary && (
        <div className="grid-4" style={{ marginBottom: "1.25rem" }}>
          <div className="kpi">
            <div className="kpi-label">Total transactions</div>
            <div className="kpi-value">{summary.total_transactions}</div>
          </div>
          <div className="kpi">
            <div className="kpi-label">Needs review (&lt;{Math.round(summary.confidence_threshold * 100)}%)</div>
            <div className={`kpi-value ${summary.needs_review_count > 0 ? "amber" : "positive"}`}>
              {summary.needs_review_count}
            </div>
          </div>
          <div className="kpi">
            <div className="kpi-label">User corrections</div>
            <div className="kpi-value">{summary.user_corrected_count}</div>
          </div>
          <div className="kpi">
            <div className="kpi-label">Measured ML train time</div>
            <div className="kpi-value">
              {summary.last_model_run
                ? `${(summary.last_model_run.training_seconds * 1000).toFixed(1)} ms`
                : "—"}
            </div>
          </div>
        </div>
      )}

      {error && (
        <div className="alert alert-danger" role="alert">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {feedback && (
        <div
          className={`alert ${feedback.kind === "success" ? "alert-success" : "alert-danger"}`}
          role="status"
        >
          <CheckCircle2 size={18} />
          <span>{feedback.text}</span>
        </div>
      )}

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <Tags size={20} />
              Transactions &amp; Smart Categorisation
            </h2>
            <p className="card-subtitle">
              Merchant rules run first, then local TF-IDF + Logistic Regression. Changing a category saves an override, updates matching merchants, and retrains immediately.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-outline"
            onClick={handleRecategorize}
            disabled={retraining || (summary?.total_transactions ?? 0) === 0}
          >
            {retraining ? <Loader2 size={16} className="spin" /> : <RefreshCw size={16} />}
            Re-run categoriser
          </button>
        </div>

        {/* Filter bar */}
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: "0.6rem",
            alignItems: "center",
            justifyContent: "space-between",
            marginBottom: "1rem",
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
            <button
              type="button"
              className={`btn ${view === "all" ? "btn-primary" : "btn-outline"}`}
              onClick={() => setView("all")}
            >
              All ({summary?.total_transactions ?? 0})
            </button>
            <button
              type="button"
              className={`btn ${view === "review" ? "btn-primary" : "btn-outline"}`}
              onClick={() => setView("review")}
            >
              Review Queue ({summary?.needs_review_count ?? 0})
            </button>
            <button
              type="button"
              className={`btn ${view === "unusual" ? "btn-primary" : "btn-outline"}`}
              onClick={() => setView("unusual")}
            >
              Unusual ({anomalyMap.size})
            </button>
            <button
              type="button"
              className={`btn ${view === "refund_transfer" ? "btn-primary" : "btn-outline"}`}
              onClick={() => setView("refund_transfer")}
            >
              Refunds &amp; Transfers ({summary?.refunds_transfers_count ?? 0})
            </button>
            <button
              type="button"
              className={`btn ${view === "user" ? "btn-primary" : "btn-outline"}`}
              onClick={() => setView("user")}
            >
              User Corrected ({summary?.user_corrected_count ?? 0})
            </button>
          </div>

          <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
            <select
              aria-label="Filter by category"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              style={{
                padding: "0.48rem 0.65rem",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-strong)",
              }}
            >
              <option value="">All categories</option>
              {(summary?.available_categories ?? []).map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
            <input
              type="search"
              placeholder="Search description or merchant…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{
                minWidth: "230px",
                padding: "0.48rem 0.65rem",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-strong)",
              }}
            />
          </div>
        </div>

        {loading ? (
          <div className="empty-state">Loading transactions…</div>
        ) : transactions.length === 0 ? (
          <div className="empty-state">
            {summary?.total_transactions === 0
              ? "No transactions stored yet. Upload a CSV or click Load demo data."
              : "No transactions match the current filter."}
          </div>
        ) : (
          <>
            <div style={{ marginBottom: "0.6rem", fontSize: "0.86rem", color: "var(--text-muted)" }}>
              Showing {transactions.length} of {total} matching transaction(s).
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Description</th>
                    <th>Merchant Key</th>
                    <th>Category (edit to teach)</th>
                    <th>Source</th>
                    <th className="num">Confidence</th>
                    <th className="num">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {transactions.map((tx) => (
                    <tr key={tx.id}>
                      <td className="mono">{tx.tx_date}</td>
                      <td>
                        <div>{tx.description}</div>
                        <div style={{ display: "flex", gap: "0.35rem", marginTop: "0.2rem", flexWrap: "wrap" }}>
                          {tx.needs_review && (
                            <span className="badge badge-amber">needs review</span>
                          )}
                          {anomalyMap.has(tx.id) && (
                            <span className="badge badge-amber">unusual</span>
                          )}
                          {tx.is_refund_or_transfer && (
                            <span className="badge badge-teal">not income / spend</span>
                          )}
                        </div>
                        {anomalyMap.has(tx.id) && (
                          <div className="field-hint" style={{ color: "#9a5704", marginTop: "0.18rem" }}>
                            {anomalyMap.get(tx.id)?.reason}
                          </div>
                        )}
                      </td>
                      <td className="mono" style={{ color: "var(--text-muted)" }}>
                        {tx.merchant_norm}
                      </td>
                      <td>
                        <select
                          aria-label={`Category for ${tx.merchant_norm}`}
                          value={tx.category}
                          disabled={busyId === tx.id}
                          onChange={(e) => void handleCorrectCategory(tx, e.target.value)}
                          style={{
                            padding: "0.32rem 0.5rem",
                            borderRadius: "var(--radius-sm)",
                            border: "1px solid var(--border-strong)",
                            background: "#ffffff",
                            fontWeight: 600,
                            color: "var(--navy)",
                          }}
                        >
                          {(summary?.available_categories ?? [tx.category]).map((cat) => (
                            <option key={cat} value={cat}>
                              {cat}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>{sourceBadge(tx.category_source)}</td>
                      <td className="num mono">
                        {tx.category_confidence !== null
                          ? `${Math.round(tx.category_confidence * 100)}%`
                          : "—"}
                      </td>
                      <td className={`num ${tx.amount_paise >= 0 ? "amount-credit" : "amount-debit"}`}>
                        {formatINR(tx.amount_paise, { showPaise: true, showPlus: true })}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>

      {summary && summary.by_category.length > 0 && (
        <section className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Category Breakdown</h3>
              <p className="card-subtitle">
                Computed deterministically in Python from integer paise sums.
              </p>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Category</th>
                  <th className="num">Transactions</th>
                  <th className="num">Total Debits</th>
                  <th className="num">Total Credits</th>
                </tr>
              </thead>
              <tbody>
                {summary.by_category.map((row) => (
                  <tr key={row.category}>
                    <td>
                      <span className="badge">{row.category}</span>
                    </td>
                    <td className="num">{row.count}</td>
                    <td className="num amount-debit">
                      {row.debit_paise > 0 ? formatINR(-row.debit_paise) : "—"}
                    </td>
                    <td className="num amount-credit">
                      {row.credit_paise > 0 ? formatINR(row.credit_paise, { showPlus: true }) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
