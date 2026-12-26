import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, Play, ShieldCheck, SlidersHorizontal } from "lucide-react";
import { api } from "../api/client";
import type { RecurringRule, WhatIfAdjustment, WhatIfResponse } from "../api/types";
import { CashFlowChart } from "../components/CashFlowChart";
import { formatINR, rupeesInputToPaise } from "../lib/money";

interface WhatIfPageProps {
  refreshKey: number;
}

type ScenarioKind = WhatIfAdjustment["type"];

export function WhatIfPage({ refreshKey }: WhatIfPageProps) {
  const [kind, setKind] = useState<ScenarioKind>("new_emi");
  const [horizonDays, setHorizonDays] = useState(30);
  const [scenarioName, setScenarioName] = useState("New EMI check");
  const [amountInput, setAmountInput] = useState("3000");
  const [dayInput, setDayInput] = useState("15");
  const [endDayInput, setEndDayInput] = useState("30");
  const [tenureInput, setTenureInput] = useState("12");
  const [labelInput, setLabelInput] = useState("New Loan EMI");
  const [incomeDirection, setIncomeDirection] = useState<"increase" | "decrease">("increase");
  const [selectedRuleId, setSelectedRuleId] = useState<string>("");
  const [rules, setRules] = useState<RecurringRule[]>([]);

  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<WhatIfResponse | null>(null);

  useEffect(() => {
    api
      .listRecurring()
      .then((res) => {
        const exp = res.rules.filter((r) => r.direction === "expense" && r.status !== "dismissed");
        setRules(exp);
        if (exp.length > 0 && !selectedRuleId) setSelectedRuleId(String(exp[0].id));
      })
      .catch(() => {
        // surfaced when running simulation
      });
  }, [refreshKey, selectedRuleId]);

  const buildAdjustment = (): WhatIfAdjustment | null => {
    if (kind === "new_emi") {
      const amt = rupeesInputToPaise(amountInput);
      const day = Number.parseInt(dayInput, 10);
      const tenure = Number.parseInt(tenureInput, 10);
      if (!amt || amt <= 0 || Number.isNaN(day) || day < 1 || day > 31) return null;
      return { type: "new_emi", amount_paise: amt, day_of_month: day, tenure_months: Number.isNaN(tenure) ? 12 : tenure, label: labelInput || "New EMI" };
    }
    if (kind === "income_change") {
      const amt = rupeesInputToPaise(amountInput);
      if (!amt || amt <= 0) return null;
      const delta = incomeDirection === "increase" ? amt : -amt;
      return { type: "income_change", delta_paise: delta, label: labelInput || "Income change" };
    }
    if (kind === "spending_reduction") {
      const amt = rupeesInputToPaise(amountInput);
      const sDay = Number.parseInt(dayInput, 10);
      const eDay = Number.parseInt(endDayInput, 10);
      if (!amt || amt <= 0 || Number.isNaN(sDay) || Number.isNaN(eDay) || eDay < sDay) return null;
      return { type: "spending_reduction", total_reduction_paise: amt, start_day: sDay, end_day: eDay };
    }
    if (kind === "one_time_expense") {
      const amt = rupeesInputToPaise(amountInput);
      const dayIdx = Number.parseInt(dayInput, 10);
      if (!amt || amt <= 0 || Number.isNaN(dayIdx) || dayIdx < 1) return null;
      return { type: "one_time_expense", amount_paise: amt, day_index: dayIdx, label: labelInput || "One-time expense" };
    }
    if (kind === "move_payment") {
      const newDay = Number.parseInt(dayInput, 10);
      if (!selectedRuleId || Number.isNaN(newDay) || newDay < 1) return null;
      return { type: "move_payment", rule_id: Number(selectedRuleId), new_day_index: newDay };
    }
    if (!selectedRuleId) return null;
    return { type: "cancel_payment", rule_id: Number(selectedRuleId) };
  };

  const runSimulation = async (overrideAdj?: WhatIfAdjustment, overrideName?: string) => {
    const adj = overrideAdj ?? buildAdjustment();
    if (!adj) {
      setError("Please check your scenario inputs (amounts > ₹0 and valid day numbers).");
      return;
    }
    setRunning(true);
    setError(null);
    try {
      const res = await api.simulateWhatIf({
        scenario_name: overrideName ?? scenarioName,
        horizon_days: horizonDays,
        adjustments: [adj],
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation failed.");
    } finally {
      setRunning(false);
    }
  };

  const applyPreset = (
    name: string,
    newKind: ScenarioKind,
    adj: WhatIfAdjustment,
    amt: string,
    d: string,
    ed = "30"
  ) => {
    setScenarioName(name);
    setKind(newKind);
    setAmountInput(amt);
    setDayInput(d);
    setEndDayInput(ed);
    void runSimulation(adj, name);
  };

  return (
    <div>
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <SlidersHorizontal size={20} />
              What-If Scenario Simulator
            </h2>
            <p className="card-subtitle">
              Test an EMI, income change, spending cut, one-time expense, or moved/cancelled bill on the exact same forecast engine. <strong>Never modifies stored data.</strong>
            </p>
          </div>
          <span className="badge badge-teal">
            <ShieldCheck size={13} style={{ marginRight: "0.25rem" }} /> Non-mutating
          </span>
        </div>

        {/* One-click Demo Presets */}
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginBottom: "1rem" }}>
          <button
            type="button"
            className="btn btn-outline"
            onClick={() =>
              applyPreset(
                "New EMI ₹3,000 on day 15",
                "new_emi",
                { type: "new_emi", amount_paise: 300000, day_of_month: 15, tenure_months: 12, label: "New EMI" },
                "3000",
                "15"
              )
            }
          >
            Preset: New EMI ₹3,000 (day 15)
          </button>
          <button
            type="button"
            className="btn btn-outline"
            onClick={() =>
              applyPreset(
                "Spend ₹5,000 less (days 11–30)",
                "spending_reduction",
                { type: "spending_reduction", total_reduction_paise: 500000, start_day: 11, end_day: 30 },
                "5000",
                "11",
                "30"
              )
            }
          >
            Preset: Spend ₹5,000 less (days 11–30)
          </button>
          <button
            type="button"
            className="btn btn-outline"
            onClick={() =>
              applyPreset(
                "Extra income +₹5,000",
                "income_change",
                { type: "income_change", delta_paise: 500000, label: "Extra income" },
                "5000",
                "1"
              )
            }
          >
            Preset: +₹5,000 income
          </button>
          <button
            type="button"
            className="btn btn-outline"
            onClick={() =>
              applyPreset(
                "One-time expense ₹4,000 (day 12)",
                "one_time_expense",
                { type: "one_time_expense", amount_paise: 400000, day_index: 12, label: "Unexpected repair" },
                "4000",
                "12"
              )
            }
          >
            Preset: One-time ₹4,000 (day 12)
          </button>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void runSimulation();
          }}
        >
          <div className="grid-3">
            <div className="field">
              <label htmlFor="wi-kind">Scenario type</label>
              <select id="wi-kind" value={kind} onChange={(e) => setKind(e.target.value as ScenarioKind)}>
                <option value="new_emi">Add a new EMI</option>
                <option value="spending_reduction">Reduce variable spending</option>
                <option value="income_change">Change income</option>
                <option value="one_time_expense">Add one-time expense</option>
                <option value="move_payment">Move scheduled payment (if provider allows)</option>
                <option value="cancel_payment">Cancel scheduled payment (simulated)</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="wi-name">Scenario label</label>
              <input id="wi-name" value={scenarioName} onChange={(e) => setScenarioName(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="wi-horizon">Horizon (days)</label>
              <select id="wi-horizon" value={horizonDays} onChange={(e) => setHorizonDays(Number(e.target.value))}>
                <option value={30}>30 days</option>
                <option value={60}>60 days</option>
                <option value={90}>90 days</option>
              </select>
            </div>

            {kind === "new_emi" && (
              <>
                <div className="field">
                  <label htmlFor="wi-amt">EMI amount (₹)</label>
                  <input id="wi-amt" value={amountInput} onChange={(e) => setAmountInput(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="wi-day">Day of month (1–31)</label>
                  <input id="wi-day" type="number" min={1} max={31} value={dayInput} onChange={(e) => setDayInput(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="wi-tenure">Tenure (months)</label>
                  <input id="wi-tenure" type="number" min={1} max={360} value={tenureInput} onChange={(e) => setTenureInput(e.target.value)} />
                </div>
              </>
            )}

            {kind === "spending_reduction" && (
              <>
                <div className="field">
                  <label htmlFor="wi-amt">Total reduction (₹)</label>
                  <input id="wi-amt" value={amountInput} onChange={(e) => setAmountInput(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="wi-day">Start day</label>
                  <input id="wi-day" type="number" min={1} max={horizonDays} value={dayInput} onChange={(e) => setDayInput(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="wi-end-day">End day</label>
                  <input id="wi-end-day" type="number" min={1} max={horizonDays} value={endDayInput} onChange={(e) => setEndDayInput(e.target.value)} />
                </div>
              </>
            )}

            {kind === "income_change" && (
              <>
                <div className="field">
                  <label htmlFor="wi-dir">Direction</label>
                  <select id="wi-dir" value={incomeDirection} onChange={(e) => setIncomeDirection(e.target.value as "increase" | "decrease")}>
                    <option value="increase">Increase (+)</option>
                    <option value="decrease">Decrease (−)</option>
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="wi-amt">Amount (₹)</label>
                  <input id="wi-amt" value={amountInput} onChange={(e) => setAmountInput(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="wi-label">Note</label>
                  <input id="wi-label" value={labelInput} onChange={(e) => setLabelInput(e.target.value)} />
                </div>
              </>
            )}

            {kind === "one_time_expense" && (
              <>
                <div className="field">
                  <label htmlFor="wi-amt">Expense amount (₹)</label>
                  <input id="wi-amt" value={amountInput} onChange={(e) => setAmountInput(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="wi-day">Forecast day #</label>
                  <input id="wi-day" type="number" min={1} max={horizonDays} value={dayInput} onChange={(e) => setDayInput(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="wi-label">Description</label>
                  <input id="wi-label" value={labelInput} onChange={(e) => setLabelInput(e.target.value)} />
                </div>
              </>
            )}

            {(kind === "move_payment" || kind === "cancel_payment") && (
              <>
                <div className="field">
                  <label htmlFor="wi-rule">Recurring payment</label>
                  <select id="wi-rule" value={selectedRuleId} onChange={(e) => setSelectedRuleId(e.target.value)}>
                    {rules.length === 0 && <option value="">No recurring expenses</option>}
                    {rules.map((r) => (
                      <option key={r.id} value={String(r.id)}>
                        {r.label} ({formatINR(r.typical_amount_paise)})
                      </option>
                    ))}
                  </select>
                </div>
                {kind === "move_payment" && (
                  <div className="field">
                    <label htmlFor="wi-day">New forecast day # (only if provider allows)</label>
                    <input id="wi-day" type="number" min={1} max={horizonDays} value={dayInput} onChange={(e) => setDayInput(e.target.value)} />
                  </div>
                )}
              </>
            )}
          </div>

          <div style={{ marginTop: "1rem", display: "flex", justifyContent: "flex-end" }}>
            <button type="submit" className="btn btn-primary" disabled={running}>
              {running ? <Loader2 size={16} className="spin" /> : <Play size={16} />}
              Run simulation
            </button>
          </div>
        </form>
      </section>

      {error && (
        <div className="alert alert-danger" role="alert">
          <AlertTriangle size={18} />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <>
          <div className="grid-4" style={{ marginBottom: "1.25rem" }}>
            <div className="kpi">
              <div className="kpi-label">Baseline Day-{result.horizon_days}</div>
              <div className="kpi-value">{formatINR(result.baseline_ending_balance_paise)}</div>
            </div>
            <div className="kpi">
              <div className="kpi-label">Scenario Day-{result.horizon_days}</div>
              <div className={`kpi-value ${result.scenario_ending_balance_paise < result.safety_limit_paise ? "danger" : "positive"}`}>
                {formatINR(result.scenario_ending_balance_paise)}
              </div>
            </div>
            <div className="kpi">
              <div className="kpi-label">Ending Difference</div>
              <div className={`kpi-value ${result.ending_delta_paise >= 0 ? "positive" : "danger"}`}>
                {formatINR(result.ending_delta_paise, { showPlus: true })}
              </div>
            </div>
            <div className="kpi">
              <div className="kpi-label">Lowest Balance Delta</div>
              <div className={`kpi-value ${result.lowest_delta_paise >= 0 ? "positive" : "danger"}`}>
                {formatINR(result.lowest_delta_paise, { showPlus: true })}
              </div>
            </div>
          </div>

          <section className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">Baseline vs. Scenario Comparison (estimate)</h3>
                <p className="card-subtitle">
                  Navy dashed = baseline · Solid teal = {result.scenario_name} · Amber dashed = safety limit {formatINR(result.safety_limit_paise)}.
                </p>
              </div>
              <span className={`badge ${result.scenario_alerts.has_alert ? "badge-amber" : "badge-teal"}`}>
                Scenario: {result.scenario_alerts.severity}
              </span>
            </div>

            <div className={`alert ${result.scenario_alerts.has_alert ? "alert-warning" : "alert-success"}`}>
              <CheckCircle2 size={18} />
              <div>
                <div><strong>Applied:</strong> {result.applied_notes.join(" ")}</div>
                <div><strong>Alert change:</strong> {result.baseline_alerts.severity} → <strong>{result.scenario_alerts.severity}</strong>. {result.scenario_alerts.summary_message}</div>
              </div>
            </div>

            <CashFlowChart
              forecastDays={result.baseline_days}
              scenarioDays={result.scenario_days}
              scenarioLabel={result.scenario_name}
              safetyLimitPaise={result.safety_limit_paise}
              firstBreachDate={result.scenario_alerts.first_breach_date}
              height={390}
            />
          </section>
        </>
      )}
    </div>
  );
}
