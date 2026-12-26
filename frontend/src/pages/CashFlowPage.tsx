import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Calendar, TrendingUp } from "lucide-react";
import { api } from "../api/client";
import type { AlertsResponse, ForecastResponse } from "../api/types";
import { CashFlowChart } from "../components/CashFlowChart";
import { formatINR } from "../lib/money";

interface CashFlowPageProps {
  refreshKey: number;
}

export function CashFlowPage({ refreshKey }: CashFlowPageProps) {
  const [horizon, setHorizon] = useState(30);
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [alerts, setAlerts] = useState<AlertsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadForecast = useCallback(async (h: number) => {
    setLoading(true);
    setError(null);
    try {
      const [fc, al] = await Promise.all([api.getForecast(h), api.getAlerts(h)]);
      setForecast(fc);
      setAlerts(al);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load cash-flow projection.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadForecast(horizon);
  }, [loadForecast, horizon, refreshKey]);

  return (
    <div>
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <TrendingUp size={20} />
              Daily Cash-Flow Projection (estimate)
            </h2>
            <p className="card-subtitle">
              Formula: <code>closing = opening + scheduled income − scheduled payments − variable spend estimate</code>
            </p>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
            <Calendar size={16} color="var(--text-muted)" />
            {[15, 30, 60, 90].map((h) => (
              <button
                key={h}
                type="button"
                className={`btn ${horizon === h ? "btn-primary" : "btn-outline"}`}
                style={{ padding: "0.35rem 0.7rem" }}
                onClick={() => setHorizon(h)}
              >
                {h}d
              </button>
            ))}
          </div>
        </div>

        {loading ? (
          <div className="empty-state">Running {horizon}-day forecast…</div>
        ) : error ? (
          <div className="alert alert-danger" role="alert">
            <AlertTriangle size={18} />
            <span>{error}</span>
          </div>
        ) : forecast && alerts ? (
          <>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "0.85rem" }}>
              <span className="badge badge-teal">Method: {forecast.method_used}</span>
              <span className="badge">Range basis: {forecast.range_basis}</span>
              <span className="badge">
                Daily error spread: {formatINR(forecast.daily_error_spread_paise, { showPaise: true })}
              </span>
              {alerts.first_breach_date && (
                <span className="badge badge-amber">
                  Stress point: {alerts.first_breach_date} (day {alerts.first_breach_day_index})
                </span>
              )}
            </div>

            <CashFlowChart
              actualHistory={forecast.actual_history}
              forecastDays={forecast.days}
              safetyLimitPaise={forecast.safety_limit_paise}
              firstBreachDate={alerts.first_breach_date}
              height={400}
            />

            <div className="field-hint" style={{ marginTop: "0.5rem" }}>
              Forecasts are estimates shown as a range, never exact. Informational tool, not financial advice.
            </div>
          </>
        ) : null}
      </section>

      {forecast && (
        <section className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Day-by-Day Breakdown (estimate)</h3>
              <p className="card-subtitle">
                From {forecast.start_date} across {forecast.horizon_days} days. All amounts in integer paise formatted as ₹.
              </p>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Day</th>
                  <th>Date</th>
                  <th className="num">Opening</th>
                  <th className="num">Income</th>
                  <th className="num">Scheduled Out</th>
                  <th className="num">Variable Est.</th>
                  <th className="num">Closing Est.</th>
                  <th className="num">Range (Low – High)</th>
                  <th>Events</th>
                </tr>
              </thead>
              <tbody>
                {forecast.days.map((d) => {
                  const belowLimit = d.closing_balance_paise < forecast.safety_limit_paise;
                  return (
                    <tr
                      key={d.date}
                      style={belowLimit ? { background: "#fff8ee" } : undefined}
                    >
                      <td className="mono">{d.day_index}</td>
                      <td className="mono">{d.date}</td>
                      <td className="num">{formatINR(d.opening_balance_paise)}</td>
                      <td className="num amount-credit">
                        {d.scheduled_income_paise > 0 ? formatINR(d.scheduled_income_paise, { showPlus: true }) : "—"}
                      </td>
                      <td className="num amount-debit">
                        {d.scheduled_payments_paise > 0 ? formatINR(-d.scheduled_payments_paise) : "—"}
                      </td>
                      <td className="num">{formatINR(-d.variable_spend_paise)}</td>
                      <td className={`num ${belowLimit ? "amount-debit" : ""}`}>
                        <strong>{formatINR(d.closing_balance_paise)}</strong>
                      </td>
                      <td className="num mono" style={{ color: "var(--text-muted)" }}>
                        {formatINR(d.lower_balance_paise)} – {formatINR(d.upper_balance_paise)}
                      </td>
                      <td>
                        {d.events.map((ev, i) => (
                          <span
                            key={`${ev.label}-${i}`}
                            className={`badge ${ev.amount_paise > 0 ? "badge-teal" : ""}`}
                            style={{ marginRight: "0.25rem", marginBottom: "0.15rem" }}
                          >
                            {ev.label}
                          </span>
                        ))}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
