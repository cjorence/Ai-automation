import React, { useState } from "react";
import {
  ArrowRight,
  Bot,
  Flame,
  Loader2,
  RotateCcw,
  Send,
  Sparkles,
  Zap,
} from "lucide-react";
import { createLead } from "../api";
import { ActivityLogTimeline, LeadStatusBadge, UrgencyBadge } from "./StatusBadges";

const SAMPLE_LEADS = {
  high: {
    client_name: "Elena Vance",
    client_email: "elena.vance@northstarops.io",
    company: "Northstar Ops",
    raw_message:
      "URGENT: Our HubSpot-to-Slack lead routing automation broke after an API token update and we are losing inbound demo requests today. We need someone ASAP to restore the webhook pipeline, add retry logging, and ship a fix before tomorrow's product launch.",
  },
  medium: {
    client_name: "Marcus Rivera",
    client_email: "mrivera@brightcart.co",
    company: "BrightCart Logistics",
    raw_message:
      "We want to automate our weekly client onboarding workflow next month by connecting Typeform, Notion, and automated welcome emails via API. Looking for a clean internal dashboard where our ops team can review drafts before sending.",
  },
  low: {
    client_name: "Hannah Lee",
    client_email: "hannah@vervecollective.design",
    company: "Verve Design Collective",
    raw_message:
      "Exploring ideas for an AI-assisted intake form on our studio website sometime next quarter. No hard deadline yet—just curious about typical timelines and how human review works.",
  },
};

const EMPTY_FORM = {
  client_name: "",
  client_email: "",
  company: "",
  raw_message: "",
};

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function validateForm(values) {
  const errors = {};
  if (values.client_name.trim().length < 2) {
    errors.client_name = "Enter a client name (at least 2 characters).";
  }
  if (!EMAIL_PATTERN.test(values.client_email.trim())) {
    errors.client_email = "Enter a valid work email (e.g. elena@company.io).";
  }
  if (values.company.trim().length < 2) {
    errors.company = "Enter a company name (at least 2 characters).";
  }
  const msgLen = values.raw_message.trim().length;
  if (msgLen < 10) {
    errors.raw_message = `Inquiry must be at least 10 characters (${msgLen}/10).`;
  } else if (msgLen > 4000) {
    errors.raw_message = "Inquiry cannot exceed 4,000 characters.";
  }
  return errors;
}

export default function IntakeFormTab({ onLeadCreated, onOpenInDashboard }) {
  const [form, setForm] = useState(EMPTY_FORM);
  const [fieldErrors, setFieldErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [serverError, setServerError] = useState("");
  const [lastResult, setLastResult] = useState(null);

  function updateField(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }));
    if (fieldErrors[field]) {
      setFieldErrors((prev) => ({ ...prev, [field]: "" }));
    }
    if (serverError) setServerError("");
  }

  function fillSample(presetKey) {
    setForm(SAMPLE_LEADS[presetKey]);
    setFieldErrors({});
    setServerError("");
  }

  function resetForm() {
    setForm(EMPTY_FORM);
    setFieldErrors({});
    setServerError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setServerError("");

    const errors = validateForm(form);
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors);
      return;
    }

    setSubmitting(true);
    try {
      const created = await createLead({
        client_name: form.client_name.trim(),
        client_email: form.client_email.trim(),
        company: form.company.trim(),
        raw_message: form.raw_message.trim(),
      });
      setLastResult(created);
      setForm(EMPTY_FORM);
      setFieldErrors({});
      onLeadCreated(created);
    } catch (err) {
      setServerError(err.message || "Failed to submit lead.");
    } finally {
      setSubmitting(false);
    }
  }

  const trimmedMsgLength = form.raw_message.trim().length;

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      {/* Left: Intake Form */}
      <section className="lg:col-span-7 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              Client Intake Form
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              Submissions trigger automated AI triage, urgency classification,
              and high-priority webhook alerts.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => fillSample("high")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-rose-700 focus:outline-none focus:ring-2 focus:ring-rose-500 focus:ring-offset-1"
            >
              <Flame className="h-3.5 w-3.5" />
              Fill Sample High-Urgency Lead
            </button>
            <button
              type="button"
              onClick={() => fillSample("medium")}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-100"
            >
              Sample Medium
            </button>
            <button
              type="button"
              onClick={() => fillSample("low")}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-100"
            >
              Sample Low
            </button>
          </div>
        </div>

        <form onSubmit={handleSubmit} noValidate className="mt-5 space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="client_name"
                className="block text-xs font-semibold uppercase tracking-wide text-slate-600"
              >
                Client Name
              </label>
              <input
                id="client_name"
                type="text"
                aria-invalid={Boolean(fieldErrors.client_name)}
                value={form.client_name}
                onChange={(e) => updateField("client_name", e.target.value)}
                placeholder="e.g. Elena Vance"
                className={`mt-1.5 w-full rounded-lg border px-3 py-2 text-sm text-slate-900 placeholder-slate-400 shadow-sm focus:outline-none focus:ring-2 ${
                  fieldErrors.client_name
                    ? "border-rose-400 focus:border-rose-500 focus:ring-rose-500/20"
                    : "border-slate-300 focus:border-indigo-500 focus:ring-indigo-500/20"
                }`}
              />
              {fieldErrors.client_name && (
                <p className="mt-1 text-xs font-medium text-rose-600">
                  {fieldErrors.client_name}
                </p>
              )}
            </div>

            <div>
              <label
                htmlFor="client_email"
                className="block text-xs font-semibold uppercase tracking-wide text-slate-600"
              >
                Work Email
              </label>
              <input
                id="client_email"
                type="email"
                aria-invalid={Boolean(fieldErrors.client_email)}
                value={form.client_email}
                onChange={(e) => updateField("client_email", e.target.value)}
                placeholder="elena@company.io"
                className={`mt-1.5 w-full rounded-lg border px-3 py-2 text-sm text-slate-900 placeholder-slate-400 shadow-sm focus:outline-none focus:ring-2 ${
                  fieldErrors.client_email
                    ? "border-rose-400 focus:border-rose-500 focus:ring-rose-500/20"
                    : "border-slate-300 focus:border-indigo-500 focus:ring-indigo-500/20"
                }`}
              />
              {fieldErrors.client_email && (
                <p className="mt-1 text-xs font-medium text-rose-600">
                  {fieldErrors.client_email}
                </p>
              )}
            </div>
          </div>

          <div>
            <label
              htmlFor="company"
              className="block text-xs font-semibold uppercase tracking-wide text-slate-600"
            >
              Company
            </label>
            <input
              id="company"
              type="text"
              aria-invalid={Boolean(fieldErrors.company)}
              value={form.company}
              onChange={(e) => updateField("company", e.target.value)}
              placeholder="e.g. Northstar Ops"
              className={`mt-1.5 w-full rounded-lg border px-3 py-2 text-sm text-slate-900 placeholder-slate-400 shadow-sm focus:outline-none focus:ring-2 ${
                fieldErrors.company
                  ? "border-rose-400 focus:border-rose-500 focus:ring-rose-500/20"
                  : "border-slate-300 focus:border-indigo-500 focus:ring-indigo-500/20"
              }`}
            />
            {fieldErrors.company && (
              <p className="mt-1 text-xs font-medium text-rose-600">
                {fieldErrors.company}
              </p>
            )}
          </div>

          <div>
            <div className="flex items-center justify-between">
              <label
                htmlFor="raw_message"
                className="block text-xs font-semibold uppercase tracking-wide text-slate-600"
              >
                Project / Automation Request
              </label>
              <span
                className={`text-[11px] ${
                  trimmedMsgLength >= 10 ? "text-slate-400" : "text-amber-600"
                }`}
              >
                {trimmedMsgLength}/4000 chars (min 10)
              </span>
            </div>
            <textarea
              id="raw_message"
              rows={5}
              aria-invalid={Boolean(fieldErrors.raw_message)}
              value={form.raw_message}
              onChange={(e) => updateField("raw_message", e.target.value)}
              placeholder="Describe the workflow bottleneck, tools to connect, and target timeline..."
              className={`mt-1.5 w-full rounded-lg border px-3 py-2 text-sm text-slate-900 placeholder-slate-400 shadow-sm focus:outline-none focus:ring-2 ${
                fieldErrors.raw_message
                  ? "border-rose-400 focus:border-rose-500 focus:ring-rose-500/20"
                  : "border-slate-300 focus:border-indigo-500 focus:ring-indigo-500/20"
              }`}
            />
            {fieldErrors.raw_message && (
              <p className="mt-1 text-xs font-medium text-rose-600">
                {fieldErrors.raw_message}
              </p>
            )}
          </div>

          {serverError && (
            <div
              role="alert"
              className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700"
            >
              {serverError}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <span className="inline-flex items-center gap-1.5 text-xs text-slate-500">
              <Zap className="h-3.5 w-3.5 text-indigo-500" />
              Structured Gemini triage + persistent DB
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={resetForm}
                disabled={submitting}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-50 disabled:opacity-50"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Clear
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Running AI Triage...
                  </>
                ) : (
                  <>
                    <Send className="h-4 w-4" />
                    Submit &amp; Run Automation
                  </>
                )}
              </button>
            </div>
          </div>
        </form>
      </section>

      {/* Right: Live Automation Execution Preview */}
      <aside className="lg:col-span-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2 border-b border-slate-100 pb-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
            <Bot className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Pipeline Execution Trace
            </h3>
            <p className="text-xs text-slate-500">
              Real-time observability for every intake event
            </p>
          </div>
        </div>

        {!lastResult ? (
          <div className="mt-6 rounded-xl border border-dashed border-slate-200 bg-slate-50/70 p-6 text-center">
            <Sparkles className="mx-auto h-7 w-7 text-indigo-400" />
            <p className="mt-3 text-sm font-medium text-slate-800">
              Ready to triage an inbound lead
            </p>
            <p className="mt-1 text-xs leading-relaxed text-slate-500">
              Click{" "}
              <span className="font-semibold text-rose-600">
                Fill Sample High-Urgency Lead
              </span>{" "}
              and submit to watch the pipeline run:
              <br />
              Form Received &rarr; Gemini Parsed &rarr; Webhook Fired.
            </p>
          </div>
        ) : (
          <div className="mt-5 space-y-5">
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="text-xs font-medium text-slate-500">
                    Lead #{lastResult.id} &middot; {lastResult.company}
                  </span>
                  <h4 className="text-sm font-semibold text-slate-900">
                    {lastResult.client_name}
                  </h4>
                </div>
                <div className="flex items-center gap-2">
                  <UrgencyBadge urgency={lastResult.urgency} />
                  <LeadStatusBadge status={lastResult.status} />
                </div>
              </div>
              <p className="mt-2.5 text-xs leading-relaxed text-slate-700">
                {lastResult.ai_summary}
              </p>
              <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[11px]">
                <span className="rounded-md bg-indigo-50 px-2 py-0.5 font-medium text-indigo-700">
                  {lastResult.category}
                </span>
                <span className="rounded-md bg-slate-200/70 px-2 py-0.5 font-medium text-slate-700">
                  Route: {lastResult.assigned_team}
                </span>
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200/80 pt-2.5 text-xs text-slate-500">
                <span>Est. Timeline: {lastResult.estimated_timeline}</span>
                <span className="rounded bg-white px-2 py-0.5 font-mono text-[11px] text-slate-600 ring-1 ring-slate-200">
                  source: {lastResult.triage_source}
                </span>
              </div>
            </div>

            <div>
              <h4 className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
                Automation Activity Log
              </h4>
              <ActivityLogTimeline logs={lastResult.logs} />
            </div>

            <button
              type="button"
              onClick={() => onOpenInDashboard(lastResult)}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-2.5 text-sm font-semibold text-indigo-700 transition hover:bg-indigo-100"
            >
              Review Draft &amp; Approve in Ops Dashboard
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        )}
      </aside>
    </div>
  );
}
