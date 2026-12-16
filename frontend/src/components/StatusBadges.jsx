import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  MinusCircle,
  XCircle,
} from "lucide-react";

const URGENCY_STYLES = {
  High: "bg-rose-50 text-rose-700 ring-rose-600/20",
  Medium: "bg-amber-50 text-amber-700 ring-amber-600/20",
  Low: "bg-slate-100 text-slate-700 ring-slate-500/20",
};

const STATUS_STYLES = {
  New: "bg-indigo-50 text-indigo-700 ring-indigo-600/20",
  Approved: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  Rejected: "bg-slate-100 text-slate-600 ring-slate-500/20",
};

const LOG_STATUS_META = {
  success: {
    icon: CheckCircle2,
    badge: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
    iconColor: "text-emerald-600",
  },
  warning: {
    icon: AlertTriangle,
    badge: "bg-amber-50 text-amber-700 ring-amber-600/20",
    iconColor: "text-amber-600",
  },
  error: {
    icon: XCircle,
    badge: "bg-rose-50 text-rose-700 ring-rose-600/20",
    iconColor: "text-rose-600",
  },
  skipped: {
    icon: MinusCircle,
    badge: "bg-slate-100 text-slate-600 ring-slate-500/20",
    iconColor: "text-slate-400",
  },
};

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
  const style = STATUS_STYLES[status] || STATUS_STYLES.New;
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${style}`}
    >
      {status}
    </span>
  );
}

const SOURCE_LABELS = {
  web_form: { label: "Built-in Form", style: "bg-slate-100 text-slate-600" },
  tally_webhook: { label: "Tally Webhook", style: "bg-violet-50 text-violet-700 ring-1 ring-inset ring-violet-600/20" },
  typeform_webhook: { label: "Typeform Webhook", style: "bg-sky-50 text-sky-700 ring-1 ring-inset ring-sky-600/20" },
  external_webhook: { label: "External Webhook", style: "bg-teal-50 text-teal-700 ring-1 ring-inset ring-teal-600/20" },
};

export function SourceChannelBadge({ channel }) {
  const meta = SOURCE_LABELS[channel] || {
    label: channel || "External Webhook",
    style: "bg-teal-50 text-teal-700 ring-1 ring-inset ring-teal-600/20",
  };
  return (
    <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-medium ${meta.style}`}>
      {meta.label}
    </span>
  );
}

export function ActivityLogTimeline({ logs = [] }) {
  if (!logs.length) {
    return (
      <p className="text-sm text-slate-500 italic">No automation events recorded yet.</p>
    );
  }

  return (
    <ol className="space-y-3">
      {logs.map((log, index) => {
        const meta = LOG_STATUS_META[log.status] || LOG_STATUS_META.skipped;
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
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold text-slate-900">{log.step}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${meta.badge}`}
                  >
                    {log.status}
                  </span>
                </div>
                <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                  <Clock className="h-3 w-3" />
                  {log.duration_ms}ms
                </span>
              </div>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">{log.detail}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
