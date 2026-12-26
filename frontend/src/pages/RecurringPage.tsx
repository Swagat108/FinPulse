import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CalendarClock,
  Check,
  CheckCircle2,
  Loader2,
  Plus,
  RefreshCw,
  Repeat,
  Target,
  Trash2,
  X,
} from "lucide-react";
import { api } from "../api/client";
import type { GoalItem, PlannedItem, RecurringListResponse, RecurringRule } from "../api/types";
import { formatINR, rupeesInputToPaise } from "../lib/money";

interface RecurringPageProps {
  asOfDate: string;
  refreshKey: number;
  onDataChanged: () => Promise<void>;
}

export function RecurringPage({ asOfDate, refreshKey, onDataChanged }: RecurringPageProps) {
  const [data, setData] = useState<RecurringListResponse | null>(null);
  const [planned, setPlanned] = useState<PlannedItem[]>([]);
  const [goals, setGoals] = useState<GoalItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [detecting, setDetecting] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<{ kind: "success" | "danger"; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Manual recurring form
  const [label, setLabel] = useState("");
  const [direction, setDirection] = useState<"income" | "expense">("expense");
  const [cadence, setCadence] = useState<"weekly" | "biweekly" | "monthly" | "quarterly">("monthly");
  const [amountInput, setAmountInput] = useState("");
  const [nextDate, setNextDate] = useState(asOfDate);
  const [category, setCategory] = useState("Bills");

  // Planned one-time item form
  const [pLabel, setPLabel] = useState("");
  const [pDate, setPDate] = useState(asOfDate);
  const [pAmount, setPAmount] = useState("");
  const [pType, setPType] = useState<"income" | "bill" | "planned_expense">("bill");

  // Goal form
  const [gName, setGName] = useState("");
  const [gTarget, setGTarget] = useState("");
  const [gSaved, setGSaved] = useState("0");
  const [gDate, setGDate] = useState("");

  useEffect(() => {
    setNextDate(asOfDate);
    setPDate(asOfDate);
  }, [asOfDate]);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [rec, pl, gl] = await Promise.all([
        api.listRecurring(),
        api.listPlannedItems(),
        api.listGoals(),
      ]);
      setData(rec);
      setPlanned(pl);
      setGoals(gl);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load recurring items.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll, refreshKey]);

  const handleDetect = async () => {
    setDetecting(true);
    setFeedback(null);
    try {
      const res = await api.detectRecurring();
      setFeedback({
        kind: "success",
        text: `Detection complete: ${res.detected_new} new, ${res.updated_existing} updated, ${res.preserved_user_rules} user rule(s) preserved. Linked ${res.linked_transactions} historical transaction(s) so they are counted once.`,
      });
      await loadAll();
      await onDataChanged();
    } catch (err) {
      setFeedback({
        kind: "danger",
        text: err instanceof Error ? err.message : "Detection failed.",
      });
    } finally {
      setDetecting(false);
    }
  };

  const handleStatus = async (rule: RecurringRule, status: "confirmed" | "dismissed" | "detected") => {
    setBusyId(rule.id);
    setFeedback(null);
    try {
      await api.updateRecurring(rule.id, { status });
      setFeedback({
        kind: "success",
        text: `"${rule.label}" marked as ${status}.`,
      });
      await loadAll();
      await onDataChanged();
    } catch (err) {
      setFeedback({
        kind: "danger",
        text: err instanceof Error ? err.message : "Failed to update recurring rule.",
      });
    } finally {
      setBusyId(null);
    }
  };

  const handleDeleteRule = async (rule: RecurringRule) => {
    setBusyId(rule.id);
    setFeedback(null);
    try {
      await api.deleteRecurring(rule.id);
      setFeedback({ kind: "success", text: `Removed "${rule.label}".` });
      await loadAll();
      await onDataChanged();
    } catch (err) {
      setFeedback({
        kind: "danger",
        text: err instanceof Error ? err.message : "Failed to delete recurring rule.",
      });
    } finally {
      setBusyId(null);
    }
  };

  const handleAddManual = async (e: React.FormEvent) => {
    e.preventDefault();
    const paise = rupeesInputToPaise(amountInput);
    if (!label.trim() || paise === null || paise <= 0) {
      setFeedback({ kind: "danger", text: "Enter a label and positive amount in ₹." });
      return;
    }
    try {
      await api.createRecurring({
        label: label.trim(),
        direction,
        cadence,
        typical_amount_paise: paise,
        next_expected_date: nextDate,
        category: category.trim() || (direction === "income" ? "Income" : "Bills"),
      });
      setLabel("");
      setAmountInput("");
      setFeedback({ kind: "success", text: "Added manual recurring rule." });
      await loadAll();
      await onDataChanged();
    } catch (err) {
      setFeedback({
        kind: "danger",
        text: err instanceof Error ? err.message : "Failed to add recurring rule.",
      });
    }
  };

  const handleAddPlanned = async (e: React.FormEvent) => {
    e.preventDefault();
    const paise = rupeesInputToPaise(pAmount);
    if (!pLabel.trim() || paise === null || paise <= 0) {
      setFeedback({ kind: "danger", text: "Enter a valid upcoming item label and amount." });
      return;
    }
    try {
      await api.createPlannedItem({
        label: pLabel.trim(),
        item_date: pDate,
        amount_paise: pType === "income" ? paise : -paise,
        item_type: pType,
        category: pType === "income" ? "Income" : pType === "bill" ? "Bills" : "Planned",
      });
      setPLabel("");
      setPAmount("");
      setFeedback({ kind: "success", text: "Added upcoming item." });
      await loadAll();
    } catch (err) {
      setFeedback({
        kind: "danger",
        text: err instanceof Error ? err.message : "Failed to add upcoming item.",
      });
    }
  };

  const handleAddGoal = async (e: React.FormEvent) => {
    e.preventDefault();
    const target = rupeesInputToPaise(gTarget);
    const saved = rupeesInputToPaise(gSaved);
    if (!gName.trim() || target === null || target <= 0 || saved === null || saved < 0) {
      setFeedback({ kind: "danger", text: "Enter a valid goal name, target (> 0), and saved amount (≥ 0)." });
      return;
    }
    try {
      await api.createGoal({
        name: gName.trim(),
        target_amount_paise: target,
        current_saved_paise: saved,
        target_date: gDate || null,
      });
      setGName("");
      setGTarget("");
      setGSaved("0");
      setGDate("");
      setFeedback({ kind: "success", text: "Added financial goal." });
      await loadAll();
    } catch (err) {
      setFeedback({
        kind: "danger",
        text: err instanceof Error ? err.message : "Failed to add goal.",
      });
    }
  };

  const incomeRules = (data?.rules ?? []).filter((r) => r.direction === "income" && r.status !== "dismissed");
  const expenseRules = (data?.rules ?? []).filter((r) => r.direction === "expense" && r.status !== "dismissed");
  const dismissedRules = (data?.rules ?? []).filter((r) => r.status === "dismissed");

  const renderTable = (rules: RecurringRule[], emptyText: string) => {
    if (rules.length === 0) return <div className="empty-state">{emptyText}</div>;
    return (
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Label</th>
              <th>Category</th>
              <th>Cadence</th>
              <th>Next Expected</th>
              <th>Status</th>
              <th className="num">Typical Amount</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {rules.map((r) => (
              <tr key={r.id}>
                <td>
                  <strong>{r.label}</strong>
                  {r.is_manual && (
                    <span className="badge" style={{ marginLeft: "0.4rem" }}>
                      manual
                    </span>
                  )}
                </td>
                <td>
                  <span className="badge">{r.category}</span>
                </td>
                <td>{r.cadence}</td>
                <td className="mono">{r.next_expected_date ?? "—"}</td>
                <td>
                  <span
                    className={`badge ${
                      r.status === "confirmed"
                        ? "badge-teal"
                        : r.status === "detected"
                        ? "badge-amber"
                        : ""
                    }`}
                  >
                    {r.status}
                  </span>
                </td>
                <td className={`num ${r.typical_amount_paise >= 0 ? "amount-credit" : "amount-debit"}`}>
                  {formatINR(r.typical_amount_paise, { showPlus: true })}
                </td>
                <td>
                  <div style={{ display: "flex", gap: "0.35rem", flexWrap: "nowrap" }}>
                    {r.status !== "confirmed" && (
                      <button
                        type="button"
                        className="btn btn-teal"
                        style={{ padding: "0.3rem 0.6rem", fontSize: "0.8rem" }}
                        disabled={busyId === r.id}
                        onClick={() => void handleStatus(r, "confirmed")}
                        title="Confirm recurring payment"
                      >
                        <Check size={14} /> Confirm
                      </button>
                    )}
                    {r.status !== "dismissed" && (
                      <button
                        type="button"
                        className="btn btn-outline"
                        style={{ padding: "0.3rem 0.6rem", fontSize: "0.8rem" }}
                        disabled={busyId === r.id}
                        onClick={() => void handleStatus(r, "dismissed")}
                        title="Dismiss (not recurring)"
                      >
                        <X size={14} /> Dismiss
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn btn-outline"
                      style={{ padding: "0.3rem 0.5rem", fontSize: "0.8rem", color: "var(--danger)" }}
                      disabled={busyId === r.id}
                      onClick={() => void handleDeleteRule(r)}
                      title="Delete rule"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  };

  return (
    <div>
      {data && (
        <div className="grid-4" style={{ marginBottom: "1.25rem" }}>
          <div className="kpi">
            <div className="kpi-label">Recurring income / month</div>
            <div className="kpi-value positive">
              {formatINR(data.active_monthly_income_paise, { showPlus: true })}
            </div>
          </div>
          <div className="kpi">
            <div className="kpi-label">Recurring expenses / month</div>
            <div className="kpi-value danger">
              {formatINR(-data.active_monthly_expense_paise)}
            </div>
          </div>
          <div className="kpi">
            <div className="kpi-label">Confirmed rules</div>
            <div className="kpi-value">{data.confirmed_count}</div>
          </div>
          <div className="kpi">
            <div className="kpi-label">Detected (to review)</div>
            <div className={`kpi-value ${data.detected_count > 0 ? "amber" : ""}`}>
              {data.detected_count}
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
        <div className={`alert ${feedback.kind === "success" ? "alert-success" : "alert-danger"}`} role="status">
          <CheckCircle2 size={18} />
          <span>{feedback.text}</span>
        </div>
      )}

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <Repeat size={20} />
              Detected &amp; Confirmed Recurring Payments
            </h2>
            <p className="card-subtitle">
              Active recurring items are linked and excluded from historical variable spend so each payment is counted once. Next dates are always &gt; <code>{asOfDate}</code>.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleDetect}
            disabled={detecting}
          >
            {detecting ? <Loader2 size={16} className="spin" /> : <RefreshCw size={16} />}
            Detect recurring payments
          </button>
        </div>

        {loading ? (
          <div className="empty-state">Loading recurring rules…</div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
            <div>
              <h3 className="card-title" style={{ fontSize: "1rem", marginBottom: "0.55rem" }}>
                Recurring Income ({incomeRules.length})
              </h3>
              {renderTable(incomeRules, "No recurring income detected yet. Click Detect recurring payments or add one manually.")}
            </div>
            <div>
              <h3 className="card-title" style={{ fontSize: "1rem", marginBottom: "0.55rem" }}>
                Recurring Expenses ({expenseRules.length})
              </h3>
              {renderTable(expenseRules, "No recurring expenses detected yet.")}
            </div>
            {dismissedRules.length > 0 && (
              <div>
                <h3 className="card-title" style={{ fontSize: "1rem", marginBottom: "0.55rem", color: "var(--text-muted)" }}>
                  Dismissed ({dismissedRules.length})
                </h3>
                {renderTable(dismissedRules, "")}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Add Manual Recurring Item */}
      <section className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">
              <Plus size={18} />
              Add Manual Recurring Income or Bill
            </h3>
          </div>
        </div>
        <form onSubmit={handleAddManual}>
          <div className="grid-3">
            <div className="field">
              <label htmlFor="rec-label">Label</label>
              <input id="rec-label" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Monthly SIP or Gym" required />
            </div>
            <div className="field">
              <label htmlFor="rec-dir">Direction</label>
              <select id="rec-dir" value={direction} onChange={(e) => setDirection(e.target.value as "income" | "expense")}>
                <option value="expense">Expense</option>
                <option value="income">Income</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="rec-cadence">Cadence</label>
              <select id="rec-cadence" value={cadence} onChange={(e) => setCadence(e.target.value as "weekly" | "biweekly" | "monthly" | "quarterly")}>
                <option value="monthly">Monthly</option>
                <option value="weekly">Weekly</option>
                <option value="biweekly">Biweekly</option>
                <option value="quarterly">Quarterly</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="rec-amt">Amount (₹)</label>
              <input id="rec-amt" type="text" inputMode="decimal" value={amountInput} onChange={(e) => setAmountInput(e.target.value)} placeholder="e.g. 5000" required />
            </div>
            <div className="field">
              <label htmlFor="rec-date">Next expected date</label>
              <input id="rec-date" type="date" value={nextDate} onChange={(e) => setNextDate(e.target.value)} required />
            </div>
            <div className="field">
              <label htmlFor="rec-cat">Category</label>
              <input id="rec-cat" value={category} onChange={(e) => setCategory(e.target.value)} />
            </div>
          </div>
          <div style={{ marginTop: "0.9rem", display: "flex", justifyContent: "flex-end" }}>
            <button type="submit" className="btn btn-teal">
              <Plus size={16} /> Add recurring rule
            </button>
          </div>
        </form>
      </section>

      {/* Upcoming One-Time Planned Items & Financial Goals */}
      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <CalendarClock size={18} />
                Upcoming Bills &amp; Planned Expenses
              </h3>
              <p className="card-subtitle">Only items on or after {asOfDate} are shown.</p>
            </div>
          </div>
          {planned.length === 0 ? (
            <div className="empty-state" style={{ marginBottom: "1rem" }}>No upcoming one-time items.</div>
          ) : (
            <div className="table-wrap" style={{ marginBottom: "1rem" }}>
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Label</th>
                    <th className="num">Amount</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {planned.map((item) => (
                    <tr key={item.id}>
                      <td className="mono">{item.item_date}</td>
                      <td>{item.label}</td>
                      <td className={`num ${item.amount_paise >= 0 ? "amount-credit" : "amount-debit"}`}>
                        {formatINR(item.amount_paise, { showPlus: true })}
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-outline"
                          style={{ padding: "0.25rem 0.45rem", color: "var(--danger)" }}
                          onClick={async () => {
                            await api.deletePlannedItem(item.id);
                            await loadAll();
                          }}
                        >
                          <Trash2 size={14} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <form onSubmit={handleAddPlanned} className="grid-2">
            <div className="field">
              <label htmlFor="p-label">Label</label>
              <input id="p-label" value={pLabel} onChange={(e) => setPLabel(e.target.value)} placeholder="e.g. Insurance renewal" required />
            </div>
            <div className="field">
              <label htmlFor="p-type">Type</label>
              <select id="p-type" value={pType} onChange={(e) => setPType(e.target.value as "income" | "bill" | "planned_expense")}>
                <option value="bill">Upcoming bill</option>
                <option value="planned_expense">Planned expense</option>
                <option value="income">One-time income</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="p-date">Date</label>
              <input id="p-date" type="date" value={pDate} onChange={(e) => setPDate(e.target.value)} required />
            </div>
            <div className="field">
              <label htmlFor="p-amt">Amount (₹)</label>
              <input id="p-amt" type="text" inputMode="decimal" value={pAmount} onChange={(e) => setPAmount(e.target.value)} required />
            </div>
            <div style={{ gridColumn: "1 / -1", display: "flex", justifyContent: "flex-end" }}>
              <button type="submit" className="btn btn-outline">
                <Plus size={15} /> Add planned item
              </button>
            </div>
          </form>
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <Target size={18} />
                Financial Goals
              </h3>
              <p className="card-subtitle">Track savings targets alongside your cash-flow plan.</p>
            </div>
          </div>
          {goals.length === 0 ? (
            <div className="empty-state" style={{ marginBottom: "1rem" }}>No financial goals yet.</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem", marginBottom: "1rem" }}>
              {goals.map((g) => {
                const pct = Math.min(100, Math.round((g.current_saved_paise / g.target_amount_paise) * 100));
                return (
                  <div key={g.id} className="kpi">
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <strong>{g.name}</strong>
                      <button
                        type="button"
                        className="btn btn-outline"
                        style={{ padding: "0.2rem 0.45rem", color: "var(--danger)" }}
                        onClick={async () => {
                          await api.deleteGoal(g.id);
                          await loadAll();
                        }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                    <div style={{ fontSize: "0.9rem", color: "var(--text-muted)", marginTop: "0.2rem" }}>
                      {formatINR(g.current_saved_paise)} / {formatINR(g.target_amount_paise)} ({pct}%)
                      {g.target_date ? ` · target ${g.target_date}` : ""}
                    </div>
                    <div style={{ height: "8px", background: "var(--border)", borderRadius: "999px", marginTop: "0.45rem", overflow: "hidden" }}>
                      <div style={{ width: `${pct}%`, height: "100%", background: "var(--teal)" }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
          <form onSubmit={handleAddGoal} className="grid-2">
            <div className="field">
              <label htmlFor="g-name">Goal name</label>
              <input id="g-name" value={gName} onChange={(e) => setGName(e.target.value)} placeholder="e.g. Emergency Fund" required />
            </div>
            <div className="field">
              <label htmlFor="g-target">Target (₹)</label>
              <input id="g-target" type="text" inputMode="decimal" value={gTarget} onChange={(e) => setGTarget(e.target.value)} required />
            </div>
            <div className="field">
              <label htmlFor="g-saved">Saved so far (₹)</label>
              <input id="g-saved" type="text" inputMode="decimal" value={gSaved} onChange={(e) => setGSaved(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="g-date">Target date (optional)</label>
              <input id="g-date" type="date" value={gDate} onChange={(e) => setGDate(e.target.value)} />
            </div>
            <div style={{ gridColumn: "1 / -1", display: "flex", justifyContent: "flex-end" }}>
              <button type="submit" className="btn btn-outline">
                <Plus size={15} /> Add goal
              </button>
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}
