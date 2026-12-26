import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Database,
  FileSpreadsheet,
  Info,
  LayoutDashboard,
  MessageSquare,
  Repeat,
  ShieldCheck,
  SlidersHorizontal,
  Trash2,
  TrendingUp,
} from "lucide-react";
import { api } from "./api/client";
import type { Settings, SystemHealth } from "./api/types";
import { UploadPage } from "./pages/UploadPage";
import { TransactionsPage } from "./pages/TransactionsPage";
import { RecurringPage } from "./pages/RecurringPage";
import { OverviewPage } from "./pages/OverviewPage";
import { CashFlowPage } from "./pages/CashFlowPage";
import { WhatIfPage } from "./pages/WhatIfPage";
import { AssistantPage } from "./pages/AssistantPage";

type TabId = "upload" | "overview" | "cashflow" | "transactions" | "recurring" | "whatif" | "assistant";

interface NavItem {
  id: TabId;
  label: string;
  phase?: string;
  enabled: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Overview", enabled: true },
  { id: "cashflow", label: "Cash Flow", enabled: true },
  { id: "upload", label: "Upload & Mapping", enabled: true },
  { id: "transactions", label: "Transactions", enabled: true },
  { id: "recurring", label: "Recurring", enabled: true },
  { id: "whatif", label: "What-If", enabled: true },
  { id: "assistant", label: "Assistant", enabled: true },
];

function navIcon(id: TabId) {
  switch (id) {
    case "upload":
      return <FileSpreadsheet size={17} />;
    case "overview":
      return <LayoutDashboard size={17} />;
    case "cashflow":
      return <TrendingUp size={17} />;
    case "transactions":
      return <Database size={17} />;
    case "recurring":
      return <Repeat size={17} />;
    case "whatif":
      return <SlidersHorizontal size={17} />;
    case "assistant":
      return <MessageSquare size={17} />;
  }
}

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [loading, setLoading] = useState(true);
  const [apiError, setApiError] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState(false);
  const [bannerMsg, setBannerMsg] = useState<{ kind: "success" | "danger"; text: string } | null>(null);
  const [showWipeModal, setShowWipeModal] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  const loadCore = useCallback(async () => {
    try {
      setApiError(null);
      const [h, s] = await Promise.all([api.health(), api.getSettings()]);
      setHealth(h);
      setSettings(s);
    } catch (err) {
      setApiError(
        err instanceof Error
          ? `Cannot reach local backend at 127.0.0.1: ${err.message}`
          : "Cannot reach local backend."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadCore();
  }, [loadCore]);

  const handleLoadDemo = async () => {
    setBusyAction(true);
    setBannerMsg(null);
    try {
      const res = await api.loadDemo("synthetic_6m");
      setBannerMsg({
        kind: "success",
        text: `Loaded demo dataset (${res.inserted_rows} transactions, as of ${res.as_of_date}).`,
      });
      await loadCore();
      setRefreshKey((k) => k + 1);
    } catch (err) {
      setBannerMsg({
        kind: "danger",
        text: err instanceof Error ? err.message : "Failed to load demo data.",
      });
    } finally {
      setBusyAction(false);
    }
  };

  const handleWipeAll = async () => {
    setBusyAction(true);
    setBannerMsg(null);
    try {
      await api.wipeAllData();
      setShowWipeModal(false);
      setBannerMsg({ kind: "success", text: "All local financial records have been deleted." });
      await loadCore();
      setRefreshKey((k) => k + 1);
    } catch (err) {
      setBannerMsg({
        kind: "danger",
        text: err instanceof Error ? err.message : "Failed to delete data.",
      });
    } finally {
      setBusyAction(false);
    }
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <div className="brand-mark">FP</div>
            <div>
              <div className="brand-title">FinPulse</div>
              <div className="brand-sub">Team FinSyntax · TechFiesta&apos;27 (FT-05)</div>
            </div>
          </div>
          <div className="topbar-actions">
            <span className="pill-offline" title="Bound strictly to 127.0.0.1 with zero cloud calls">
              <ShieldCheck size={15} />
              100% Local · Offline
            </span>
            <button
              type="button"
              className="btn btn-teal"
              onClick={handleLoadDemo}
              disabled={busyAction || Boolean(apiError)}
            >
              Load demo data
            </button>
            <button
              type="button"
              className="btn btn-danger-outline"
              onClick={() => setShowWipeModal(true)}
              disabled={busyAction || Boolean(apiError)}
            >
              <Trash2 size={15} />
              Delete all my data
            </button>
          </div>
        </div>
      </header>

      <nav className="nav-bar" aria-label="Primary navigation">
        <div className="nav-inner">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-tab ${activeTab === item.id ? "active" : ""}`}
              disabled={!item.enabled}
              onClick={() => setActiveTab(item.id)}
            >
              {navIcon(item.id)}
              {item.label}
              {item.phase && <span className="phase-chip">{item.phase}</span>}
            </button>
          ))}
        </div>
      </nav>

      <main className="main-content">
        <div className="disclaimer-banner">
          <span style={{ display: "inline-flex", alignItems: "center", gap: "0.45rem" }}>
            <Info size={16} />
            <strong>Informational tool, not financial advice.</strong> Forecasts are estimates shown as a range, never exact.
          </span>
          {health && (
            <span className="mono" style={{ color: "var(--text-muted)" }}>
              as_of_date: {health.as_of_date} · {health.transactions_count} txns stored
            </span>
          )}
        </div>

        {apiError && (
          <div className="alert alert-danger" role="alert">
            <AlertTriangle size={18} />
            <div>{apiError}</div>
          </div>
        )}

        {bannerMsg && (
          <div
            className={`alert ${bannerMsg.kind === "success" ? "alert-success" : "alert-danger"}`}
            role="status"
          >
            <span>{bannerMsg.text}</span>
          </div>
        )}

        {loading ? (
          <div className="empty-state">Connecting to local FinPulse engine…</div>
        ) : activeTab === "overview" ? (
          <OverviewPage
            refreshKey={refreshKey}
            txCount={health?.transactions_count ?? 0}
            onNavigate={(tab) => setActiveTab(tab)}
          />
        ) : activeTab === "cashflow" ? (
          <CashFlowPage refreshKey={refreshKey} />
        ) : activeTab === "upload" ? (
          <UploadPage
            settings={settings}
            refreshKey={refreshKey}
            onDataChanged={async () => {
              await loadCore();
              setRefreshKey((k) => k + 1);
            }}
          />
        ) : activeTab === "transactions" ? (
          <TransactionsPage
            refreshKey={refreshKey}
            onDataChanged={async () => {
              await loadCore();
              setRefreshKey((k) => k + 1);
            }}
          />
        ) : activeTab === "recurring" ? (
          <RecurringPage
            asOfDate={settings?.as_of_date ?? health?.as_of_date ?? "2026-10-31"}
            refreshKey={refreshKey}
            onDataChanged={async () => {
              await loadCore();
              setRefreshKey((k) => k + 1);
            }}
          />
        ) : activeTab === "whatif" ? (
          <WhatIfPage refreshKey={refreshKey} />
        ) : (
          activeTab === "assistant" && <AssistantPage />
        )}
      </main>

      <footer className="footer">
        <div className="footer-inner">
          <span>FinPulse runs locally on 127.0.0.1 with SQLite storage. No data leaves your device.</span>
          <span>FinPulse v1.0-demo · Team FinSyntax (TechFiesta&apos;27 FT-05)</span>
        </div>
      </footer>

      {showWipeModal && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="wipe-title">
          <div className="modal-box">
            <h2 id="wipe-title" className="card-title" style={{ marginBottom: "0.5rem" }}>
              <AlertTriangle size={20} color="var(--danger)" />
              Delete all local data?
            </h2>
            <p className="card-subtitle" style={{ marginBottom: "1.2rem" }}>
              This permanently clears all imported transactions, import batches, category overrides, recurring rules, planned items, and goals from your local SQLite database.
            </p>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.6rem" }}>
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => setShowWipeModal(false)}
                disabled={busyAction}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger"
                onClick={handleWipeAll}
                disabled={busyAction}
              >
                {busyAction ? "Deleting…" : "Yes, delete everything"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
