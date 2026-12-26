import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ActualBalancePoint, ForecastDay, ScheduledEvent } from "../api/types";
import { formatINR } from "../lib/money";

interface CashFlowChartProps {
  actualHistory?: ActualBalancePoint[];
  forecastDays: ForecastDay[];
  safetyLimitPaise: number;
  firstBreachDate?: string | null;
  scenarioDays?: ForecastDay[];
  scenarioLabel?: string;
  height?: number;
}

interface ChartPoint {
  date: string;
  shortDate: string;
  actual?: number;
  predicted?: number;
  rangeBase?: number;
  rangeSpan?: number;
  lower?: number;
  upper?: number;
  scenario?: number;
  events: ScheduledEvent[];
  isForecast: boolean;
}

function shortDateLabel(iso: string): string {
  // Format YYYY-MM-DD -> DD MMM without Date()/timezone bugs
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  const m = Number.parseInt(parts[1], 10);
  const d = Number.parseInt(parts[2], 10);
  return `${d} ${months[m - 1] ?? parts[1]}`;
}

function axisRupeeFormatter(paise: number): string {
  const r = paise / 100;
  if (Math.abs(r) >= 100000) return `₹${(r / 100000).toFixed(1)}L`;
  if (Math.abs(r) >= 1000) return `₹${(r / 1000).toFixed(0)}k`;
  return formatINR(Math.round(paise));
}

function CustomTooltip({
  active,
  payload,
  scenarioLabel,
}: {
  active?: boolean;
  payload?: Array<{ payload: ChartPoint }>;
  scenarioLabel?: string;
}) {
  if (!active || !payload || payload.length === 0) return null;
  const pt = payload[0].payload;
  return (
    <div
      style={{
        background: "#ffffff",
        border: "1px solid var(--border-strong)",
        borderRadius: "var(--radius-sm)",
        padding: "0.7rem 0.85rem",
        boxShadow: "var(--shadow-md)",
        fontSize: "0.86rem",
        minWidth: "220px",
      }}
    >
      <div style={{ fontWeight: 700, color: "var(--navy)", marginBottom: "0.35rem" }}>
        {pt.date} {pt.isForecast ? "(estimate)" : "(actual)"}
      </div>
      {pt.actual !== undefined && (
        <div style={{ color: "var(--teal)", fontWeight: 600 }}>
          Actual closing: {formatINR(pt.actual)}
        </div>
      )}
      {pt.predicted !== undefined && (
        <div style={{ color: "var(--navy)", fontWeight: 600 }}>
          Forecast estimate: {formatINR(pt.predicted)}
        </div>
      )}
      {pt.lower !== undefined && pt.upper !== undefined && pt.upper !== pt.lower && (
        <div style={{ color: "var(--text-muted)" }}>
          Range: {formatINR(pt.lower)} to {formatINR(pt.upper)}
        </div>
      )}
      {pt.scenario !== undefined && (
        <div style={{ color: "var(--amber)", fontWeight: 600 }}>
          {scenarioLabel ?? "Scenario"}: {formatINR(pt.scenario)}
        </div>
      )}
      {pt.events.length > 0 && (
        <div
          style={{
            marginTop: "0.45rem",
            paddingTop: "0.4rem",
            borderTop: "1px solid var(--border)",
          }}
        >
          {pt.events.map((ev, i) => (
            <div
              key={`${ev.label}-${i}`}
              style={{ display: "flex", justifyContent: "space-between", gap: "0.75rem" }}
            >
              <span>{ev.label}</span>
              <span className={ev.amount_paise >= 0 ? "amount-credit" : "amount-debit"}>
                {formatINR(ev.amount_paise, { showPlus: true })}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function CashFlowChart({
  actualHistory = [],
  forecastDays,
  safetyLimitPaise,
  firstBreachDate,
  scenarioDays,
  scenarioLabel = "What-if scenario",
  height = 360,
}: CashFlowChartProps) {
  const byDate = new Map<string, ChartPoint>();

  for (const h of actualHistory) {
    byDate.set(h.date, {
      date: h.date,
      shortDate: shortDateLabel(h.date),
      actual: h.actual_balance_paise,
      events: [],
      isForecast: false,
    });
  }

  // Bridge last actual point visually to forecast start
  const lastActual = actualHistory[actualHistory.length - 1];
  if (lastActual && forecastDays.length > 0) {
    const existing = byDate.get(lastActual.date);
    if (existing && forecastDays[0].date > lastActual.date) {
      existing.predicted = lastActual.actual_balance_paise;
      existing.rangeBase = lastActual.actual_balance_paise;
      existing.rangeSpan = 0;
    }
  }

  const scenarioMap = new Map<string, ForecastDay>();
  if (scenarioDays) {
    for (const sd of scenarioDays) scenarioMap.set(sd.date, sd);
  }

  for (const d of forecastDays) {
    const sc = scenarioMap.get(d.date);
    const existing = byDate.get(d.date);
    const pt: ChartPoint = existing ?? {
      date: d.date,
      shortDate: shortDateLabel(d.date),
      events: [],
      isForecast: true,
    };
    pt.predicted = d.closing_balance_paise;
    pt.lower = d.lower_balance_paise;
    pt.upper = d.upper_balance_paise;
    pt.rangeBase = d.lower_balance_paise;
    pt.rangeSpan = Math.max(0, d.upper_balance_paise - d.lower_balance_paise);
    pt.events = d.events;
    pt.isForecast = true;
    if (sc) {
      pt.scenario = sc.closing_balance_paise;
    }
    byDate.set(d.date, pt);
  }

  const chartData = Array.from(byDate.values()).sort((a, b) => a.date.localeCompare(b.date));
  const breachPoint = firstBreachDate
    ? chartData.find((p) => p.date === firstBreachDate && p.predicted !== undefined)
    : undefined;

  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={chartData} margin={{ top: 14, right: 20, left: 10, bottom: 8 }}>
          <CartesianGrid stroke="#e4ecf5" strokeDasharray="3 3" />
          <XAxis
            dataKey="shortDate"
            tick={{ fontSize: 12, fill: "#52657d" }}
            minTickGap={22}
          />
          <YAxis
            tickFormatter={axisRupeeFormatter}
            tick={{ fontSize: 12, fill: "#52657d" }}
            width={74}
          />
          <Tooltip content={<CustomTooltip scenarioLabel={scenarioLabel} />} />

          {/* Shaded prediction range band (stacked base transparent + span fill) */}
          <Area
            type="monotone"
            dataKey="rangeBase"
            stackId="band"
            stroke="none"
            fill="transparent"
            isAnimationActive={false}
            tooltipType="none"
          />
          <Area
            type="monotone"
            dataKey="rangeSpan"
            stackId="band"
            stroke="none"
            fill="#2c6cb0"
            fillOpacity={0.14}
            name="Forecast range"
            isAnimationActive={false}
            tooltipType="none"
          />

          <ReferenceLine
            y={safetyLimitPaise}
            stroke="#d97706"
            strokeWidth={2}
            strokeDasharray="6 4"
            label={{
              value: `Safety limit ${formatINR(safetyLimitPaise)}`,
              position: "insideTopRight",
              fill: "#b45309",
              fontSize: 12,
              fontWeight: 600,
            }}
          />

          {actualHistory.length > 0 && (
            <Line
              type="monotone"
              dataKey="actual"
              stroke="#0d9488"
              strokeWidth={2.8}
              dot={false}
              name="Actual balance"
              connectNulls={false}
              isAnimationActive={false}
            />
          )}

          <Line
            type="monotone"
            dataKey="predicted"
            stroke="#14335d"
            strokeWidth={2.6}
            strokeDasharray={actualHistory.length > 0 ? "6 4" : undefined}
            dot={false}
            name="Predicted (estimate)"
            isAnimationActive={false}
          />

          {scenarioDays && scenarioDays.length > 0 && (
            <Line
              type="monotone"
              dataKey="scenario"
              stroke="#0d9488"
              strokeWidth={2.6}
              dot={false}
              name={scenarioLabel}
              isAnimationActive={false}
            />
          )}

          {breachPoint && breachPoint.predicted !== undefined && (
            <ReferenceDot
              x={breachPoint.shortDate}
              y={breachPoint.predicted}
              r={6}
              fill="#d97706"
              stroke="#ffffff"
              strokeWidth={2}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
