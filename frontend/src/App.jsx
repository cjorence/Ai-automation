import React, { useCallback, useEffect, useState } from "react";
import { Activity, Bot, ClipboardList, LayoutDashboard } from "lucide-react";
import { fetchHealth, fetchLeads, fetchMetrics } from "./api";
import IntakeFormTab from "./components/IntakeFormTab";
import LeadDetailDrawer from "./components/LeadDetailDrawer";
import OpsDashboardTab from "./components/OpsDashboardTab";

const DEFAULT_METRICS = {
  total_leads: 0,
  high_urgency_count: 0,
  new_count: 0,
  approved_count: 0,
  rejected_count: 0,
  time_saved_minutes: 0,
};

export default function App() {
  const [activeTab, setActiveTab] = useState("intake");
  const [health, setHealth] = useState(null);
  const [metrics, setMetrics] = useState(DEFAULT_METRICS);
  const [leads, setLeads] = useState([]);
  const [filters, setFilters] = useState({ status: "", urgency: "", search: "" });
  const [loadingDashboard, setLoadingDashboard] = useState(false);
  const [selectedLead, setSelectedLead] = useState(null);
  const [apiError, setApiError] = useState("");

  const loadDashboardData = useCallback(async () => {
    setLoadingDashboard(true);
    try {
      const [metricsData, leadsData] = await Promise.all([
        fetchMetrics(),
        fetchLeads(filters),
      ]);
      setMetrics(metricsData);
      setLeads(leadsData);
      setApiError("");
    } catch (err) {
      setApiError(err.message || "Unable to reach backend API.");
    } finally {
      setLoadingDashboard(false);
    }
  }, [filters]);

  useEffect(() => {
    fetchHealth()
      .then((data) => setHealth(data))
      .catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    loadDashboardData();
  }, [loadDashboardData]);

  function handleLeadCreated() {
    loadDashboardData();
  }

  function handleOpenInDashboard(lead) {
    setActiveTab("dashboard");
    setSelectedLead(lead);
  }

  function handleLeadUpdated(updatedLead) {
    setSelectedLead(updatedLead);
    loadDashboardData();
  }

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Header */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
              <Bot className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-900 sm:text-lg">
                AI Lead Triage &amp; Internal Ops Automation
              </h1>
              <p className="text-xs text-slate-500">
                Intake &rarr; Gemini Structured Triage &rarr; Webhook Alert &rarr; Human Approval
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {health ? (
              <>
                <span
                  className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ring-1 ring-inset ${
                    health.ai_mode === "gemini"
                      ? "bg-emerald-50 text-emerald-700 ring-emerald-600/20"
                      : "bg-amber-50 text-amber-700 ring-amber-600/20"
                  }`}
                >
                  <Activity className="h-3.5 w-3.5" />
                  {health.ai_mode === "gemini"
                    ? `Gemini Live (${health.gemini_model || "gemini-3.5-flash-lite"})`
                    : "Mock Fallback Mode"}
                </span>
                <span
                  className={`rounded-full px-3 py-1 text-xs font-medium ring-1 ring-inset ${
                    health.email_mode === "resend"
                      ? "bg-indigo-50 text-indigo-700 ring-indigo-600/20"
                      : "bg-slate-100 text-slate-600 ring-slate-500/20"
                  }`}
                >
                  {health.email_mode === "resend" ? "Resend Email Live" : "Email Simulated"}
                </span>
                <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600">
                  {health.webhook_configured ? "Discord/Slack Ready" : "Alert Webhook Optional"}
                </span>
              </>
            ) : (
              <span className="rounded-full bg-rose-50 px-3 py-1 text-xs font-medium text-rose-700">
                Backend Offline
              </span>
            )}
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="mx-auto flex max-w-6xl gap-2 px-4 sm:px-6">
          <button
            type="button"
            onClick={() => setActiveTab("intake")}
            className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition ${
              activeTab === "intake"
                ? "border-indigo-600 text-indigo-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <ClipboardList className="h-4 w-4" />
            Client Intake Form
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("dashboard")}
            className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition ${
              activeTab === "dashboard"
                ? "border-indigo-600 text-indigo-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <LayoutDashboard className="h-4 w-4" />
            Internal Ops Dashboard
            {metrics.new_count > 0 && (
              <span className="rounded-full bg-indigo-100 px-2 py-0.5 text-xs font-bold text-indigo-700">
                {metrics.new_count}
              </span>
            )}
          </button>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
        {apiError && (
          <div className="mb-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {apiError} — Make sure FastAPI is running on port 8000.
          </div>
        )}

        {activeTab === "intake" ? (
          <IntakeFormTab
            onLeadCreated={handleLeadCreated}
            onOpenInDashboard={handleOpenInDashboard}
          />
        ) : (
          <OpsDashboardTab
            leads={leads}
            metrics={metrics}
            health={health}
            filters={filters}
            onFilterChange={setFilters}
            onRefresh={loadDashboardData}
            loading={loadingDashboard}
            onSelectLead={setSelectedLead}
          />
        )}
      </main>

      <LeadDetailDrawer
        lead={selectedLead}
        onClose={() => setSelectedLead(null)}
        onLeadUpdated={handleLeadUpdated}
      />
    </div>
  );
}
