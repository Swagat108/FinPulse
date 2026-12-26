import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  HeartPulse,
  Lightbulb,
  ShieldAlert,
  Target,
  TrendingDown,
} from "lucide-react";
import { api } from "../api/client";
import type { AlertsResponse, ForecastResponse, GoalItem, InsightsResponse, SmartActionsResponse } from "../api/types";
import { CashFlowChart } from "../components/CashFlowChart";
import { formatINR } from "../lib/money";

interface OverviewPageProps {
  refreshKey: number;
  txCount: number;
  onNavigate: (tab: "upload" | "cashflow" | "recurring" | "transactions") => void;
}

export function OverviewPage({ refreshKey, txCount, onNavigate }: OverviewPageProps) {
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [alerts, setAlerts] = useState<AlertsResponse | null>(null);
  const [insights, setInsights] = useState<InsightsResponse | null>(null);
  const [actions, setActions] = useState<SmartActionsResponse | null>(null);
  const [goals, setGoals] = useState<GoalItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [fc, al, ins, act, gl] = await Promise.all([
        api.getForecast(30),
        api.getAlerts(30),
        api.getInsights(31),
        api.getSmartActions(30),
        api.listGoals(),
      ]);
      setForecast(fc);
      setAlerts(al);
      setInsights(ins);
      setActions(act);
      setGoals(gl);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load dashboard overview.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview, refreshKey]);

  if (loading) {
    return <div className="empty-state">Calculating daily cash-flow estimate and alerts…</div>;
  }

  if (error) {
    return (
      <div className="alert alert-danger" role="alert">
        <AlertTriangle size={18} />
        <span>{error}</span>
      </div>
    );
  }

  if (txCount === 0 && (!forecast || forecast.days.every((d) => d.scheduled_income_paise === 0 && d.scheduled_payments_paise === 0 && d.variable_spend_paise === 0))) {
    return (
      <div className="card">
        <div className="empty-state">
          <h2 className="card-title" style={{ justifyContent: "center", marginBottom: "0.5rem" }}>
            Welcome to FinPulse
          </h2>
          <p style={{ maxWidth: "560px", margin: "0 auto 1.1rem" }}>
            Upload a bank statement CSV or click <strong>Load demo data</strong> in the top bar to see categorisation, recurring payments, daily cash-flow estimates, and low-balance alerts.
          </p>
          <button type="button" className="btn btn-primary" onClick={() => onNavigate("upload")}>
            Go to Upload &amp; Mapping <ArrowRight size={16} />
          </button>
        </div>
      </div>
    );
  }

  if (!forecast || !alerts) return null;

  const bt = forecast.backtest;

  return (
    <div>
      {/* Primary KPIs */}
      <div className="grid-4" style={{ marginBottom: "1.25rem" }}>
        <div className="kpi">
          <div className="kpi-label">Opening Balance</div>
          <div className={`kpi-value ${forecast.opening_balance_paise < 0 ? "danger" : ""}`}>
            {formatINR(forecast.opening_balance_paise)}
          </div>
          <div className="field-hint">as of {forecast.as_of_date}</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Lowest Projected (estimate)</div>
          <div className={`kpi-value ${alerts.lowest_balance_paise < alerts.safety_limit_paise ? "danger" : "positive"}`}>
            {formatINR(alerts.lowest_balance_paise)}
          </div>
          <div className="field-hint">on {alerts.lowest_balance_date}</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Day-{forecast.horizon_days} Estimate</div>
          <div className={`kpi-value ${forecast.ending_balance_paise < 0 ? "danger" : ""}`}>
            {formatINR(forecast.ending_balance_paise)}
          </div>
          <div className="field-hint">
            Range: {formatINR(forecast.ending_lower_paise)} to {formatINR(forecast.ending_upper_paise)}
          </div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Safety Limit ({formatINR(alerts.safety_limit_paise)})</div>
          <div
            className={`kpi-value ${
              alerts.severity === "ok"
                ? "positive"
                : alerts.severity === "range_warning"
                ? "amber"
                : "danger"
            }`}
          >
            {alerts.severity === "ok"
              ? "Safe"
              : alerts.severity === "range_warning"
              ? "Watch"
              : `Day ${alerts.first_breach_day_index}`}
          </div>
          <div className="field-hint">
            {alerts.first_breach_date
              ? `First breach ${alerts.first_breach_date}`
              : alerts.first_range_breach_date
              ? `Lower range dips ${alerts.first_range_breach_date}`
              : "Above limit all days"}
          </div>
        </div>
      </div>

      {/* Alert Banner & Drivers */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              {alerts.has_alert ? (
                <ShieldAlert size={20} color="var(--amber)" />
              ) : (
                <CheckCircle2 size={20} color="var(--success)" />
              )}
              Cash-Flow Alert Status
            </h2>
            <p className="card-subtitle">
              Computed in Python against your {formatINR(alerts.safety_limit_paise)} safety limit.
            </p>
          </div>
          <span
            className={`badge ${
              alerts.severity === "ok" ? "badge-teal" : "badge-amber"
            }`}
          >
            {alerts.severity}
          </span>
        </div>

        <div
          className={`alert ${
            alerts.severity === "ok"
              ? "alert-success"
              : alerts.severity === "range_warning"
              ? "alert-warning"
              : "alert-danger"
          }`}
        >
          <span>{alerts.summary_message}</span>
        </div>

        {alerts.drivers.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Payment / Driver</th>
                  <th>Category</th>
                  <th>Date</th>
                  <th>Type</th>
                  <th className="num">Impact</th>
                </tr>
              </thead>
              <tbody>
                {alerts.drivers.map((dr, idx) => (
                  <tr key={`${dr.label}-${idx}`}>
                    <td>
                      <strong>{dr.label}</strong>
                    </td>
                    <td>
                      <span className="badge">{dr.category}</span>
                    </td>
                    <td className="mono">{dr.date}</td>
                    <td>
                      {dr.is_essential ? (
                        <span className="badge badge-amber">essential</span>
                      ) : (
                        <span className="badge">{dr.source}</span>
                      )}
                    </td>
                    <td className="num amount-debit">{formatINR(dr.amount_paise)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Cash-Flow Chart Preview */}
      {actions && actions.shortfall_detected && actions.actions.length > 0 && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">
                <Lightbulb size={20} color="var(--teal)" />
                Smart Action Suggestions (Ranked by Lowest Balance)
              </h2>
              <p className="card-subtitle">
                {actions.summary} <strong>{actions.disclaimer}</strong>
              </p>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Simulated Action</th>
                  <th className="num">Revised Low (Est.)</th>
                  <th className="num">Change</th>
                  <th>Alert Status</th>
                </tr>
              </thead>
              <tbody>
                {actions.actions.map((act) => (
                  <tr key={act.id}>
                    <td className="mono"><strong>#{act.rank}</strong></td>
                    <td>
                      <strong>{act.title}</strong>
                      <div className="field-hint">{act.description}</div>
                    </td>
                    <td className={`num ${act.revised_lowest_balance_paise < alerts.safety_limit_paise ? "amount-debit" : "amount-credit"}`}>
                      {formatINR(act.revised_lowest_balance_paise)}
                    </td>
                    <td className="num amount-credit">
                      {formatINR(act.lowest_delta_paise, { showPlus: true })}
                    </td>
                    <td>
                      <span className={`badge ${act.clears_alert ? "badge-teal" : "badge-amber"}`}>
                        {act.clears_alert ? "clears alert" : act.revised_alert_severity}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <TrendingDown size={20} />
              30-Day Cash-Flow Projection (estimate)
            </h2>
            <p className="card-subtitle">
              Solid teal = actual history · Dashed navy = predicted central estimate · Shaded band = backtest error range · Amber dashed = safety limit.
            </p>
          </div>
          <button type="button" className="btn btn-outline" onClick={() => onNavigate("cashflow")}>
            Open full Cash Flow <ArrowRight size={15} />
          </button>
        </div>

        <CashFlowChart
          actualHistory={forecast.actual_history}
          forecastDays={forecast.days}
          safetyLimitPaise={forecast.safety_limit_paise}
          firstBreachDate={alerts.first_breach_date}
          height={320}
        />
      </section>

      {/* Model Honesty / Backtest + Goals */}
      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <Activity size={18} />
                Forecast Method &amp; Honest Backtest
              </h3>
              <p className="card-subtitle">
                Rolling-origin evaluation using the exact same forecasting function.
              </p>
            </div>
            <span className="badge badge-teal">{forecast.method_used}</span>
          </div>

          <div style={{ fontSize: "0.92rem", marginBottom: "0.75rem" }}>
            <div>
              <strong>Variable spend history:</strong> {forecast.variable_history_days} days (recurring payments removed)
            </div>
            <div>
              <strong>Model fit time:</strong> {(forecast.fit_seconds * 1000).toFixed(2)} ms
            </div>
            {forecast.fallback_reason && (
              <div style={{ color: "var(--amber)", marginTop: "0.25rem" }}>
                <strong>Fallback reason:</strong> {forecast.fallback_reason}
              </div>
            )}
          </div>

          {bt && bt.origin_count > 0 ? (
            <>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Method</th>
                      <th className="num">MAE / day</th>
                      <th className="num">RMSE / day</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>
                        Holt-Winters (weekly)
                        {bt.winner === "holt_winters" && (
                          <span className="badge badge-teal" style={{ marginLeft: "0.4rem" }}>
                            lower error
                          </span>
                        )}
                      </td>
                      <td className="num mono">
                        {bt.holt_winters_mae_paise !== null ? formatINR(bt.holt_winters_mae_paise, { showPaise: true }) : "—"}
                      </td>
                      <td className="num mono">
                        {bt.holt_winters_rmse_paise !== null ? formatINR(bt.holt_winters_rmse_paise, { showPaise: true }) : "—"}
                      </td>
                    </tr>
                    <tr>
                      <td>
                        Simple average
                        {bt.winner === "simple_average" && (
                          <span className="badge badge-amber" style={{ marginLeft: "0.4rem" }}>
                            lower error
                          </span>
                        )}
                      </td>
                      <td className="num mono">
                        {bt.simple_average_mae_paise !== null ? formatINR(bt.simple_average_mae_paise, { showPaise: true }) : "—"}
                      </td>
                      <td className="num mono">
                        {bt.simple_average_rmse_paise !== null ? formatINR(bt.simple_average_rmse_paise, { showPaise: true }) : "—"}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div className="field-hint" style={{ marginTop: "0.5rem" }}>
                {bt.note} Measured in {(bt.elapsed_seconds * 1000).toFixed(1)} ms.
              </div>
            </>
          ) : (
            <div className="empty-state">
              {bt?.note ?? "Need at least 14 days of variable spend history to compute rolling-origin backtest error."}
            </div>
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <HeartPulse size={18} />
                Financial Health Indicators
              </h3>
              <p className="card-subtitle">
                {insights ? `${insights.health.window_start} to ${insights.health.window_end} (${insights.health.window_days}d) · Informational, not advice.` : "Window totals excluding refunds & transfers."}
              </p>
            </div>
          </div>
          {insights ? (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {[insights.health.savings_rate, insights.health.emi_to_income_ratio].map((m) => (
                <div key={m.label} className="kpi">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span className="kpi-label">{m.label}</span>
                    <span
                      className={`badge ${
                        m.status === "healthy"
                          ? "badge-teal"
                          : m.status === "moderate" || m.status === "high" || m.status === "negative"
                          ? "badge-amber"
                          : ""
                      }`}
                    >
                      {m.status}
                    </span>
                  </div>
                  <div
                    className={`kpi-value ${
                      m.status === "healthy"
                        ? "positive"
                        : m.status === "negative" || m.status === "high"
                        ? "danger"
                        : m.status === "moderate"
                        ? "amber"
                        : ""
                    }`}
                  >
                    {m.value_pct !== null ? `${m.value_pct.toFixed(2)}%` : "N/A"}
                  </div>
                  <div className="mono" style={{ fontSize: "0.8rem", color: "var(--text-muted)", marginTop: "0.2rem" }}>
                    {m.formula_evaluated}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-state">No health data yet.</div>
          )}
        </section>
      </div>

      {/* Unusual Spending (Isolation Forest) & Goals */}
      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <AlertTriangle size={18} color="var(--amber)" />
                Unusual Spending (Isolation Forest)
              </h3>
              <p className="card-subtitle">
                {insights?.anomalies.note ?? "Flags unusual variable debits with plain-language reasons."}
              </p>
            </div>
            <button type="button" className="btn btn-outline" onClick={() => onNavigate("transactions")}>
              Review in Transactions
            </button>
          </div>
          {insights && insights.anomalies.items.length > 0 ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Description &amp; Reason</th>
                    <th className="num">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {insights.anomalies.items.slice(0, 5).map((item) => (
                    <tr key={item.tx_id}>
                      <td className="mono">{item.tx_date}</td>
                      <td>
                        <strong>{item.description}</strong>
                        <div className="field-hint">{item.reason}</div>
                      </td>
                      <td className="num amount-debit">{formatINR(item.amount_paise)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="empty-state">No unusual spending flagged.</div>
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <Target size={18} />
                Financial Goals
              </h3>
            </div>
            <button type="button" className="btn btn-outline" onClick={() => onNavigate("recurring")}>
              Manage Goals
            </button>
          </div>
          {goals.length === 0 ? (
            <div className="empty-state">No financial goals added yet.</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {goals.map((g) => {
                const pct = Math.min(100, Math.round((g.current_saved_paise / g.target_amount_paise) * 100));
                return (
                  <div key={g.id} className="kpi">
                    <strong>{g.name}</strong>
                    <div style={{ fontSize: "0.88rem", color: "var(--text-muted)", marginTop: "0.15rem" }}>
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
        </section>
      </div>
    </div>
  );
}
