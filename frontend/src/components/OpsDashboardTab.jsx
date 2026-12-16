import React, { useState } from "react";
import {
  Check,
  Clock,
  Copy,
  Flame,
  Inbox,
  Link2,
  RefreshCw,
  Search,
  Webhook,
} from "lucide-react";
import {
  LeadStatusBadge,
  SourceChannelBadge,
  UrgencyBadge,
} from "./StatusBadges";

function formatTimeSaved(minutes) {
  if (!minutes) return "0 mins";
  if (minutes < 60) return `${minutes} mins`;
  const hrs = (minutes / 60).toFixed(1).replace(/\.0$/, "");
  return `${hrs} hrs`;
}

function formatShortDate(iso) {
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

export default function OpsDashboardTab({
  leads,
  metrics,
  health,
  filters,
  onFilterChange,
  onRefresh,
  loading,
  onSelectLead,
}) {
  const [copied, setCopied] = useState(false);

  const origin =
    typeof window !== "undefined" ? window.location.origin : "http://localhost:8000";
  const baseWebhookUrl = `${origin}/api/webhooks/inbound`;
  const displayWebhookUrl = health?.webhook_secret_required
    ? `${baseWebhookUrl}?token=YOUR_WEBHOOK_SECRET`
    : baseWebhookUrl;

  async function copyWebhookUrl() {
    try {
      await navigator.clipboard.writeText(displayWebhookUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Total Leads
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
              <Inbox className="h-4 w-4" />
            </span>
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
            {metrics.total_leads}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {metrics.new_count} pending review &middot; {metrics.approved_count} approved
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              High Urgency Count
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-rose-50 text-rose-600">
              <Flame className="h-4 w-4" />
            </span>
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-rose-600">
            {metrics.high_urgency_count}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Auto-routed for immediate webhook escalation
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Time Saved
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600">
              <Clock className="h-4 w-4" />
            </span>
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-emerald-600">
            {formatTimeSaved(metrics.time_saved_minutes)}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            ~15 mins saved per triaged &amp; drafted lead
          </p>
        </div>
      </div>

      {/* External App Webhook Endpoint Card */}
      <section className="rounded-2xl border border-indigo-200/80 bg-indigo-50/40 p-4 sm:px-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Link2 className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                External App Inbound Webhook
              </h3>
              <p className="mt-0.5 text-xs text-slate-600">
                Connect <strong>Tally.so</strong>, <strong>Typeform</strong>,{" "}
                <strong>Zapier</strong>, <strong>Make</strong>, or <strong>n8n</strong>{" "}
                to send real external leads directly into Gemini triage.
              </p>
            </div>
          </div>

          <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
            <code className="max-w-full truncate rounded-lg border border-indigo-200 bg-white px-3 py-1.5 font-mono text-xs text-slate-700">
              POST {displayWebhookUrl}
            </code>
            <button
              type="button"
              onClick={copyWebhookUrl}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-700"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5" />
                  Copied
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" />
                  Copy URL
                </>
              )}
            </button>
          </div>
        </div>
      </section>

      {/* Filter Bar + Table */}
      <section className="rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <div className="relative min-w-[220px] flex-1 max-w-sm">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="search"
              value={filters.search}
              onChange={(e) => onFilterChange({ ...filters, search: e.target.value })}
              placeholder="Search client, company, or AI summary..."
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter by status"
              value={filters.status}
              onChange={(e) => onFilterChange({ ...filters, status: e.target.value })}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 focus:border-indigo-500 focus:outline-none"
            >
              <option value="">All Statuses</option>
              <option value="New">New</option>
              <option value="Approved">Approved</option>
              <option value="Rejected">Rejected</option>
            </select>

            <select
              aria-label="Filter by urgency"
              value={filters.urgency}
              onChange={(e) => onFilterChange({ ...filters, urgency: e.target.value })}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 focus:border-indigo-500 focus:outline-none"
            >
              <option value="">All Urgencies</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>

            <button
              type="button"
              onClick={onRefresh}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </button>
          </div>
        </div>

        {leads.length === 0 ? (
          <div className="px-6 py-14 text-center">
            <p className="text-sm font-medium text-slate-700">
              No leads match your current filters.
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Submit a lead from the Client Intake Form tab or clear your active filters.
            </p>
            {(filters.status || filters.urgency || filters.search) && (
              <button
                type="button"
                onClick={() => onFilterChange({ status: "", urgency: "", search: "" })}
                className="mt-4 inline-flex items-center rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
              >
                Clear filters
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Client / Company</th>
                  <th className="px-5 py-3">Source</th>
                  <th className="px-5 py-3">AI Summary</th>
                  <th className="px-5 py-3">Urgency</th>
                  <th className="px-5 py-3">Alert</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Received</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {leads.map((lead) => (
                  <tr
                    key={lead.id}
                    onClick={() => onSelectLead(lead)}
                    className="cursor-pointer transition hover:bg-indigo-50/40"
                  >
                    <td className="px-5 py-3.5 align-top">
                      <div className="font-semibold text-slate-900">
                        {lead.client_name}
                      </div>
                      <div className="text-xs text-slate-500">{lead.company}</div>
                    </td>
                    <td className="px-5 py-3.5 align-top whitespace-nowrap">
                      <SourceChannelBadge channel={lead.source_channel} />
                    </td>
                    <td className="max-w-md px-5 py-3.5 align-top">
                      <p className="line-clamp-2 text-xs leading-relaxed text-slate-700">
                        {lead.ai_summary}
                      </p>
                      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                        <span className="rounded bg-indigo-50 px-1.5 py-0.5 font-medium text-indigo-700">
                          {lead.category}
                        </span>
                        <span>&rarr; {lead.assigned_team}</span>
                        <span className="text-slate-400">&middot; Est. {lead.estimated_timeline}</span>
                      </div>
                    </td>
                    <td className="px-5 py-3.5 align-top whitespace-nowrap">
                      <UrgencyBadge urgency={lead.urgency} />
                    </td>
                    <td className="px-5 py-3.5 align-top whitespace-nowrap">
                      <span className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-600">
                        <Webhook className="h-3 w-3" />
                        {lead.webhook_status}
                      </span>
                    </td>
                    <td className="px-5 py-3.5 align-top whitespace-nowrap">
                      <LeadStatusBadge status={lead.status} />
                    </td>
                    <td className="px-5 py-3.5 align-top whitespace-nowrap text-xs text-slate-500">
                      {formatShortDate(lead.created_at)}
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
