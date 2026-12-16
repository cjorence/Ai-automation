import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  MinusCircle,
  XCircle,
} from "lucide-react";

const URGENCY_STYLES = {
  High: "bg-rose-50 text-rose-700 ring-rose-600/20",
  Medium: "bg-amber-50 text-amber-700 ring-amber-600/20",
  Low: "bg-slate-100 text-slate-700 ring-slate-500/20",
};

const STATUS_META = {
  New: {
    label: "Needs Review",
    style: "bg-indigo-50 text-indigo-700 ring-indigo-600/20",
  },
  Approved: {
    label: "Sent",
    style: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  },
  Rejected: {
    label: "Declined",
    style: "bg-slate-100 text-slate-600 ring-slate-500/20",
  },
};

const SOURCE_LABELS = {
  web_form: { label: "Web Form", style: "bg-slate-100 text-slate-600" },
  tally_webhook: {
    label: "Tally Form",
    style: "bg-violet-50 text-violet-700 ring-1 ring-inset ring-violet-600/20",
  },
  typeform_webhook: {
    label: "Typeform",
    style: "bg-sky-50 text-sky-700 ring-1 ring-inset ring-sky-600/20",
  },
  external_webhook: {
    label: "Partner Form",
    style: "bg-teal-50 text-teal-700 ring-1 ring-inset ring-teal-600/20",
  },
};

const LOG_STATUS_META = {
  success: { icon: CheckCircle2, iconColor: "text-emerald-600" },
  warning: { icon: AlertTriangle, iconColor: "text-amber-500" },
  error: { icon: XCircle, iconColor: "text-rose-600" },
  skipped: { icon: MinusCircle, iconColor: "text-slate-400" },
};

function formatFriendlyStep(log) {
  switch (log.step) {
    case "Form Received":
      return {
        title: "Inquiry Received",
        description: "Client details captured and verified.",
      };
    case "Gemini Parsed":
    case "Claude Parsed":
      return {
        title: "Summarized & Routed",
        description:
          log.status === "success"
            ? "AI summarized the request, assessed priority, and drafted a reply."
            : "Prepared summary, priority level, and suggested reply automatically.",
      };
    case "Webhook Fired":
      return {
        title: "Team Notification",
        description:
          log.status === "success"
            ? "Urgent alert posted to the team Discord channel."
            : log.status === "error"
            ? "Could not reach the team notification channel."
            : "No urgent team alert required for this priority level.",
      };
    case "Email Dispatched":
      return {
        title: log.status === "error" ? "Email Delivery Issue" : "Reply Sent",
        description:
          log.status === "error"
            ? log.detail
            : "Approved response emailed to the client.",
      };
    case "Lead Rejected":
      return {
        title: "Inquiry Declined",
        description: "Marked as declined during team review.",
      };
    default:
      return { title: log.step, description: log.detail };
  }
}

export function UrgencyBadge({ urgency }) {
  const style = URGENCY_STYLES[urgency] || URGENCY_STYLES.Low;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${style}`}
    >
      {urgency === "High" && <span className="h-1.5 w-1.5 rounded-full bg-rose-600" />}
      {urgency}
    </span>
  );
}

export function LeadStatusBadge({ status }) {
  const meta = STATUS_META[status] || STATUS_META.New;
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${meta.style}`}
    >
      {meta.label}
    </span>
  );
}

export function SourceChannelBadge({ channel }) {
  const meta = SOURCE_LABELS[channel] || {
    label: "External Form",
    style: "bg-teal-50 text-teal-700 ring-1 ring-inset ring-teal-600/20",
  };
  return (
    <span
      className={`inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-medium ${meta.style}`}
    >
      {meta.label}
    </span>
  );
}

export function ActivityLogTimeline({ logs = [] }) {
  if (!logs.length) {
    return (
      <p className="text-sm text-slate-500 italic">No activity recorded yet.</p>
    );
  }

  return (
    <ol className="space-y-3">
      {logs.map((log, index) => {
        const meta = LOG_STATUS_META[log.status] || LOG_STATUS_META.skipped;
        const friendly = formatFriendlyStep(log);
        const Icon = meta.icon;
        const isLast = index === logs.length - 1;
        return (
          <li key={log.id || `${log.step}-${index}`} className="relative flex gap-3">
            {!isLast && (
              <span
                aria-hidden="true"
                className="absolute left-3 top-7 -bottom-3 w-px bg-slate-200"
              />
            )}
            <div className="relative flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-white ring-1 ring-slate-200">
              <Icon className={`h-4 w-4 ${meta.iconColor}`} />
            </div>
            <div className="min-w-0 flex-1 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2">
              <div className="text-xs font-semibold text-slate-900">
                {friendly.title}
              </div>
              <p className="mt-0.5 text-xs leading-relaxed text-slate-600">
                {friendly.description}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
