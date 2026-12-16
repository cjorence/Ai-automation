import React, { useEffect, useState } from "react";
import {
  Building2,
  CheckCheck,
  Clock,
  Loader2,
  Mail,
  Send,
  X,
  XCircle,
} from "lucide-react";
import { approveLead, rejectLead } from "../api";
import {
  ActivityLogTimeline,
  LeadStatusBadge,
  SourceChannelBadge,
  UrgencyBadge,
} from "./StatusBadges";

export default function LeadDetailDrawer({ lead, onClose, onLeadUpdated }) {
  const [draftedReply, setDraftedReply] = useState("");
  const [busyAction, setBusyAction] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (lead) {
      setDraftedReply(lead.drafted_reply || "");
      setError("");
      setBusyAction("");
    }
  }, [lead]);

  useEffect(() => {
    if (!lead) return undefined;
    function onKeyDown(e) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [lead, onClose]);

  if (!lead) return null;

  const isApproved = lead.status === "Approved";

  async function handleApprove() {
    setError("");
    if (draftedReply.trim().length < 10) {
      setError("Reply must be at least 10 characters before dispatching.");
      return;
    }
    setBusyAction("approve");
    try {
      const updated = await approveLead(lead.id, draftedReply);
      onLeadUpdated(updated);
    } catch (err) {
      setError(err.message || "Failed to approve lead.");
    } finally {
      setBusyAction("");
    }
  }

  async function handleReject() {
    setError("");
    setBusyAction("reject");
    try {
      const updated = await rejectLead(lead.id, "Marked rejected during ops review.");
      onLeadUpdated(updated);
    } catch (err) {
      setError(err.message || "Failed to reject lead.");
    } finally {
      setBusyAction("");
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[1px]">
      <div className="fixed inset-0" onClick={onClose} aria-hidden="true" />
      <aside className="relative z-10 flex h-full w-full max-w-xl flex-col bg-white shadow-2xl">
        {/* Drawer Header */}
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs text-slate-400">#{lead.id}</span>
              <UrgencyBadge urgency={lead.urgency} />
              <LeadStatusBadge status={lead.status} />
              <SourceChannelBadge channel={lead.source_channel} />
            </div>
            <h3 className="mt-1.5 text-lg font-semibold text-slate-900">
              {lead.client_name}
            </h3>
            <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-500">
              <span className="inline-flex items-center gap-1">
                <Building2 className="h-3.5 w-3.5" />
                {lead.company}
              </span>
              <span className="inline-flex items-center gap-1">
                <Mail className="h-3.5 w-3.5" />
                {lead.client_email}
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close detail drawer"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Drawer Body */}
        <div className="flex-1 space-y-6 overflow-y-auto px-6 py-5">
          {/* AI Triage Card */}
          <div className="rounded-xl border border-indigo-100 bg-indigo-50/50 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase tracking-wide text-indigo-700">
                AI Triage Assessment
              </span>
              <span className="rounded bg-white px-2 py-0.5 font-mono text-[11px] text-slate-600 ring-1 ring-slate-200">
                {lead.triage_source}
              </span>
            </div>
            <p className="mt-2 text-sm leading-relaxed text-slate-800">
              {lead.ai_summary}
            </p>
            <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-md bg-white px-2.5 py-1 font-medium text-indigo-700 ring-1 ring-indigo-200">
                Category: {lead.category}
              </span>
              <span className="rounded-md bg-white px-2.5 py-1 font-medium text-slate-700 ring-1 ring-slate-200">
                Assigned Team: {lead.assigned_team}
              </span>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-slate-600">
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3.5 w-3.5 text-indigo-500" />
                Est. Timeline: <strong>{lead.estimated_timeline}</strong>
              </span>
              <span>
                Webhook: <strong className="font-mono">{lead.webhook_status}</strong>
              </span>
            </div>
          </div>

          {/* Raw Client Message */}
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Original Client Inquiry
            </h4>
            <p className="mt-2 whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-sm leading-relaxed text-slate-700">
              {lead.raw_message}
            </p>
          </div>

          {/* Editable Drafted Reply */}
          <div>
            <div className="flex items-center justify-between">
              <label
                htmlFor="drafted_reply_editor"
                className="text-xs font-semibold uppercase tracking-wide text-slate-500"
              >
                AI-Drafted Response (Human-in-the-Loop Review)
              </label>
              {isApproved && (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700">
                  <CheckCheck className="h-3.5 w-3.5" />
                  Dispatched
                </span>
              )}
            </div>
            <textarea
              id="drafted_reply_editor"
              rows={7}
              disabled={isApproved || Boolean(busyAction)}
              value={draftedReply}
              onChange={(e) => setDraftedReply(e.target.value)}
              className="mt-2 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm leading-relaxed text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:bg-slate-50 disabled:text-slate-600"
            />
          </div>

          {error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700">
              {error}
            </div>
          )}

          {/* Automation Activity Log */}
          <div>
            <h4 className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
              Automation Activity Log
            </h4>
            <ActivityLogTimeline logs={lead.logs} />
          </div>
        </div>

        {/* Drawer Footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50 px-6 py-4">
          {lead.status === "New" ? (
            <button
              type="button"
              disabled={Boolean(busyAction)}
              onClick={handleReject}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-100 disabled:opacity-50"
            >
              {busyAction === "reject" ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <XCircle className="h-4 w-4 text-slate-500" />
              )}
              Reject
            </button>
          ) : (
            <span className="text-xs text-slate-500">
              Current status: <strong>{lead.status}</strong>
            </span>
          )}

          <button
            type="button"
            disabled={isApproved || Boolean(busyAction)}
            onClick={handleApprove}
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            {busyAction === "approve" ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Dispatching...
              </>
            ) : isApproved ? (
              <>
                <CheckCheck className="h-4 w-4" />
                Approved &amp; Dispatched
              </>
            ) : (
              <>
                <Send className="h-4 w-4" />
                {lead.status === "Rejected" ? "Re-open & Approve" : "Approve & Dispatch"}
              </>
            )}
          </button>
        </div>
      </aside>
    </div>
  );
}
