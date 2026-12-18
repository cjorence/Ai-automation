import React, { useCallback, useEffect, useRef, useState } from "react";
import { ExternalLink } from "lucide-react";
import { fetchHealth, fetchLeads, fetchMetrics } from "./api";
import LeadDetailDrawer from "./components/LeadDetailDrawer";
import OpsDashboardTab from "./components/OpsDashboardTab";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

const DEFAULT_METRICS = {
  total_leads: 0,
  high_urgency_count: 0,
  new_count: 0,
  approved_count: 0,
  rejected_count: 0,
  time_saved_minutes: 0,
};

export default function App() {
  const [health, setHealth] = useState(null);
  const [metrics, setMetrics] = useState(DEFAULT_METRICS);
  const [leads, setLeads] = useState([]);
  const [filters, setFilters] = useState({ status: "", urgency: "", search: "" });
  const [loadingDashboard, setLoadingDashboard] = useState(false);
  const [selectedLead, setSelectedLead] = useState(null);
  const [apiError, setApiError] = useState("");
  const inFlightRef = useRef(false);
  const hasOpenedStreamRef = useRef(false);

  const loadDashboardData = useCallback(
    async ({ silent = false } = {}) => {
      if (silent && inFlightRef.current) return;
      inFlightRef.current = true;
      if (!silent) setLoadingDashboard(true);
      try {
        const [metricsData, leadsData] = await Promise.all([
          fetchMetrics(),
          fetchLeads(filters),
        ]);
        setMetrics(metricsData);
        setLeads(leadsData);
        setSelectedLead((prev) => {
          if (!prev) return prev;
          const fresh = leadsData.find((item) => item.id === prev.id);
          if (!fresh) return prev;
          if (prev.triage_source === "processing" && fresh.triage_source !== "processing") {
            return fresh;
          }
          return prev;
        });
        setApiError("");
      } catch (err) {
        if (!silent) {
          setApiError(err.message || "Unable to connect to the server.");
        }
      } finally {
        inFlightRef.current = false;
        if (!silent) setLoadingDashboard(false);
      }
    },
    [filters]
  );

  useEffect(() => {
    fetchHealth()
      .then((data) => setHealth(data))
      .catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    loadDashboardData({ silent: false });
  }, [loadDashboardData]);

  // Subscribe to instant Server-Sent Events (SSE) pushes from FastAPI
  useEffect(() => {
    const refreshSilently = () => {
      if (document.visibilityState === "visible") {
        loadDashboardData({ silent: true });
      }
    };

    const eventSource = new EventSource(`${API_BASE}/api/events`);

    const onPushEvent = () => {
      loadDashboardData({ silent: true });
    };

    eventSource.addEventListener("lead_created", onPushEvent);
    eventSource.addEventListener("lead_updated", onPushEvent);
    eventSource.onopen = () => {
      if (hasOpenedStreamRef.current) {
        loadDashboardData({ silent: true });
      }
      hasOpenedStreamRef.current = true;
    };

    window.addEventListener("focus", refreshSilently);
    document.addEventListener("visibilitychange", refreshSilently);

    return () => {
      eventSource.removeEventListener("lead_created", onPushEvent);
      eventSource.removeEventListener("lead_updated", onPushEvent);
      eventSource.close();
      window.removeEventListener("focus", refreshSilently);
      document.removeEventListener("visibilitychange", refreshSilently);
    };
  }, [loadDashboardData]);

  function handleLeadUpdated(updatedLead) {
    setSelectedLead(updatedLead);
    loadDashboardData({ silent: true });
  }

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Header */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <img
              src="/logo.svg"
              alt="Client Operations Hub logo"
              className="h-10 w-10 rounded-xl shadow-sm"
            />
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-base font-bold tracking-tight text-slate-900 sm:text-lg">
                  Client Operations Hub
                </h1>
                {metrics.new_count > 0 && (
                  <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700 ring-1 ring-inset ring-indigo-600/20">
                    {metrics.new_count} to review
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-500">
                Automated client inquiry review, team routing, and reply approval
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {health?.public_form_url && (
              <a
                href={health.public_form_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100"
              >
                Open Client Form
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}
            {health ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-600/20">
                <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" />
                Live Sync Active
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-rose-50 px-3 py-1 text-xs font-medium text-rose-700 ring-1 ring-inset ring-rose-600/20">
                <span className="h-2 w-2 rounded-full bg-rose-500" />
                Connecting...
              </span>
            )}
          </div>
        </div>
      </header>

      {/* Main Dashboard */}
      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
        {apiError && (
          <div className="mb-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {apiError}
          </div>
        )}

        <OpsDashboardTab
          leads={leads}
          metrics={metrics}
          filters={filters}
          onFilterChange={setFilters}
          onRefresh={() => loadDashboardData({ silent: false })}
          loading={loadingDashboard}
          onSelectLead={setSelectedLead}
        />
      </main>

      <LeadDetailDrawer
        lead={selectedLead}
        onClose={() => setSelectedLead(null)}
        onLeadUpdated={handleLeadUpdated}
      />
    </div>
  );
}
