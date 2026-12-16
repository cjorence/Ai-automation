"""AI lead triage service using Google Gemini (google-genai) with retry and mock fallback."""

import asyncio
from dataclasses import dataclass
import json
import os
import time
from typing import Callable
from google import genai
from google.genai import types
from pydantic import ValidationError

from app.config import Settings
from app.schemas import LeadAnalysis, LeadCreate, TriageResult

SYSTEM_PROMPT = """You are an AI Operations & Lead Triage specialist for a software and automation consultancy.
Analyze the inbound client lead and return structured JSON matching the LeadAnalysis schema:
- "summary": 1 concise sentence summarizing what the client needs and their business context.
- "urgency": "Low", "Medium", or "High" (High = active outage, immediate launch deadline <= 2 weeks, executive escalation, or high-value urgent migration; Medium = upcoming project in 2-8 weeks or clear active need; Low = early exploration, general question, or flexible timeline).
- "category": one of "Outage & Hotfix", "API & Workflow Automation", "Website & App Build", or "General Inquiry".
- "assigned_team": route to "Engineering Ops" (for outages/hotfixes), "Automation Architects" (for API/webhook/workflow integrations), "Product Studio" (for websites/dashboards/apps), or "Solutions Sales" (for general/early exploration).
- "estimated_timeline": realistic delivery estimate (e.g., "3-5 days (rapid hotfix)", "2-3 weeks", "4-6 weeks").
- "drafted_reply": warm, professional, actionable email reply addressed to the client by first name, referencing their company and specific request, and proposing a concrete next step."""

HIGH_URGENCY_KEYWORDS = (
    "urgent",
    "asap",
    "immediately",
    "today",
    "tomorrow",
    "this week",
    "outage",
    "down",
    "broken",
    "failing",
    "blocked",
    "critical",
    "emergency",
    "deadline",
    "losing leads",
    "revenue",
)

MEDIUM_URGENCY_KEYWORDS = (
    "next month",
    "q1",
    "q2",
    "q3",
    "q4",
    "automate",
    "automation",
    "integrate",
    "integration",
    "workflow",
    "dashboard",
    "internal tool",
    "crm",
    "webhook",
    "api",
)


@dataclass
class TriagePipelineOutput:
    """Outcome of the AI triage step including observability metadata."""

    result: TriageResult
    source: str  # "gemini", "gemini_retry", "mock", or "fallback_after_error"
    log_status: str  # "success" or "warning"
    log_detail: str
    duration_ms: int


def _analysis_to_triage(analysis: LeadAnalysis) -> TriageResult:
    """Map Gemini's LeadAnalysis schema to internal TriageResult storage schema."""
    return TriageResult(
        ai_summary=analysis.summary,
        urgency=analysis.urgency,
        category=analysis.category,
        assigned_team=analysis.assigned_team,
        estimated_timeline=analysis.estimated_timeline,
        drafted_reply=analysis.drafted_reply,
    )


def _infer_category_and_team(text: str, urgency: str) -> tuple[str, str]:
    if urgency == "High" or any(kw in text for kw in ("outage", "down", "broken", "failing", "hotfix")):
        return "Outage & Hotfix", "Engineering Ops"
    if any(kw in text for kw in ("automate", "automation", "integrate", "integration", "workflow", "webhook", "api", "crm")):
        return "API & Workflow Automation", "Automation Architects"
    if any(kw in text for kw in ("website", "site", "app", "dashboard", "portal", "internal tool")):
        return "Website & App Build", "Product Studio"
    return "General Inquiry", "Solutions Sales"


def build_deterministic_triage(lead: LeadCreate) -> TriageResult:
    """Generate structured triage output deterministically when GEMINI_API_KEY is absent or errors."""
    text = lead.raw_message.lower()
    first_name = lead.client_name.split()[0]

    high_hits = [kw for kw in HIGH_URGENCY_KEYWORDS if kw in text]
    medium_hits = [kw for kw in MEDIUM_URGENCY_KEYWORDS if kw in text]

    if len(high_hits) >= 2 or any(
        kw in text for kw in ("outage", "down", "asap", "immediately", "losing leads", "emergency")
    ):
        urgency = "High"
        timeline = "3-5 business days (priority triage & rapid build)"
        priority_note = "high-priority operational bottleneck"
        next_step = (
            "Given the urgency you noted, I have flagged this for immediate technical review "
            "and can jump on a 20-minute scoping call today to stabilize the workflow."
        )
    elif medium_hits or high_hits:
        urgency = "Medium"
        timeline = "2-3 weeks (scoped sprint & QA)"
        priority_note = "workflow automation and systems integration request"
        next_step = (
            "I'd love to schedule a 30-minute discovery call this week to map out your current "
            "tools, API touchpoints, and milestone plan."
        )
    else:
        urgency = "Low"
        timeline = "3-5 weeks (exploratory discovery & prototype)"
        priority_note = "early-stage exploratory inquiry"
        next_step = (
            "Whenever you're ready, feel free to share any existing documentation or preferred "
            "times next week for a brief introductory walkthrough."
        )

    summary_snippet = lead.raw_message.strip().replace("\n", " ")
    if len(summary_snippet) > 135:
        summary_snippet = summary_snippet[:132].rstrip() + "..."

    ai_summary = (
        f"{lead.company} ({lead.client_name}) submitted a {urgency.lower()}-urgency "
        f"{priority_note}: \"{summary_snippet}\""
    )

    drafted_reply = (
        f"Hi {first_name},\n\n"
        f"Thanks for reaching out on behalf of {lead.company}. I reviewed your note regarding "
        f"your automation and workflow requirements, and this looks like a strong fit for a "
        f"structured implementation.\n\n"
        f"Based on your scope, our preliminary estimate is {timeline}. {next_step}\n\n"
        f"Best regards,\n"
        f"AI Automation & Operations Team"
    )

    category, assigned_team = _infer_category_and_team(text, urgency)

    return TriageResult(
        ai_summary=ai_summary,
        urgency=urgency,
        category=category,
        assigned_team=assigned_team,
        estimated_timeline=timeline,
        drafted_reply=drafted_reply,
    )


def _extract_lead_analysis(response) -> LeadAnalysis:
    """Validate structured LeadAnalysis from a Gemini GenerateContentResponse."""
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, LeadAnalysis):
        return parsed
    if parsed is not None:
        return LeadAnalysis.model_validate(parsed)

    raw_text = (getattr(response, "text", None) or "").strip()
    if not raw_text:
        raise ValueError("Gemini returned an empty response.")
    return LeadAnalysis.model_validate_json(raw_text)


FALLBACK_GEMINI_MODELS = ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.5-flash")
_UNAVAILABLE_MODELS: set[str] = set()


def _call_gemini_sync(
    *,
    prompt: str,
    model_name: str,
    api_key: str,
    client_factory: Callable[[], genai.Client] | None = None,
):
    """Call Gemini models.generate_content with strict GenerateContentConfig schema."""
    if api_key and not os.environ.get("GEMINI_API_KEY"):
        os.environ["GEMINI_API_KEY"] = api_key

    client = client_factory() if client_factory else genai.Client()
    config_kwargs = {
        "system_instruction": SYSTEM_PROMPT,
        "temperature": 0.2,
        "response_mime_type": "application/json",
        "response_schema": LeadAnalysis,
        "http_options": types.HttpOptions(
            timeout=15000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    }
    if "lite" not in model_name.lower():
        config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
    return client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(**config_kwargs),
    )


def _candidate_models(preferred_model: str, *, skip_unavailable: bool = True) -> list[str]:
    """Build an ordered, deduplicated list of Gemini models to try."""
    ordered = [preferred_model.strip() or "gemini-3.5-flash", *FALLBACK_GEMINI_MODELS]
    deduped = list(dict.fromkeys(ordered))
    if not skip_unavailable:
        return deduped
    filtered = [m for m in deduped if m not in _UNAVAILABLE_MODELS]
    return filtered or deduped


def _is_retryable_model_error(exc: Exception) -> bool:
    """Return True for model deprecation (404) or transient availability/timeout errors."""
    msg = str(exc).lower()
    return any(
        code in msg
        for code in ("404", "503", "504", "429", "not_found", "unavailable", "timeout", "timed out", "deadline")
    )


def _call_gemini_with_model_fallback(
    *,
    prompt: str,
    preferred_model: str,
    api_key: str,
    client_factory: Callable[[], genai.Client] | None = None,
) -> tuple[object, str, str | None]:
    """Call Gemini, cascading to fallback models on 404/503/429 model availability errors."""
    candidates = _candidate_models(preferred_model, skip_unavailable=(client_factory is None))
    last_error: Exception | None = None
    switched_from: str | None = (
        preferred_model if (client_factory is None and preferred_model in _UNAVAILABLE_MODELS) else None
    )

    for idx, model_name in enumerate(candidates):
        try:
            response = _call_gemini_sync(
                prompt=prompt,
                model_name=model_name,
                api_key=api_key,
                client_factory=client_factory,
            )
            return response, model_name, switched_from
        except Exception as exc:
            last_error = exc
            if client_factory is None and ("404" in str(exc) or "NOT_FOUND" in str(exc)):
                _UNAVAILABLE_MODELS.add(model_name)
            if idx < len(candidates) - 1 and _is_retryable_model_error(exc):
                switched_from = switched_from or model_name
                continue
            raise

    assert last_error is not None
    raise last_error


async def run_ai_triage(
    lead: LeadCreate,
    settings: Settings,
    client_factory: Callable[[], genai.Client] | None = None,
) -> TriagePipelineOutput:
    """Triage a lead using Gemini (plus model & schema retry) or Mock Fallback Mode when key is missing."""
    started = time.perf_counter()

    if not settings.ai_live_enabled:
        result = build_deterministic_triage(lead)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return TriagePipelineOutput(
            result=result,
            source="mock",
            log_status="success",
            log_detail=(
                "Mock Fallback Mode active (GEMINI_API_KEY not set); generated deterministic "
                f"triage with urgency={result.urgency}."
            ),
            duration_ms=elapsed_ms,
        )

    user_prompt = (
        f"Client Name: {lead.client_name}\n"
        f"Client Email: {lead.client_email}\n"
        f"Company: {lead.company}\n"
        f"Inquiry Message:\n{lead.raw_message}"
    )
    preferred_model = settings.gemini_model or "gemini-3.5-flash"

    try:
        response, used_model, switched_from = await asyncio.to_thread(
            _call_gemini_with_model_fallback,
            prompt=user_prompt,
            preferred_model=preferred_model,
            api_key=settings.gemini_api_key,
            client_factory=client_factory,
        )
        switch_note = (
            f" (auto-switched from unavailable {switched_from})" if switched_from else ""
        )
        try:
            analysis = _extract_lead_analysis(response)
            result = _analysis_to_triage(analysis)
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            return TriagePipelineOutput(
                result=result,
                source="gemini",
                log_status="success",
                log_detail=(
                    f"Gemini ({used_model}){switch_note} returned valid LeadAnalysis JSON "
                    f"on first attempt (urgency={result.urgency})."
                ),
                duration_ms=elapsed_ms,
            )
        except (json.JSONDecodeError, ValidationError, ValueError) as first_err:
            retry_prompt = (
                f"{user_prompt}\n\n"
                f"Previous JSON output failed validation ({first_err}). "
                "Return valid JSON matching LeadAnalysis with non-empty summary (>=10 chars), "
                "urgency (Low|Medium|High), estimated_timeline, and drafted_reply (>=20 chars)."
            )
            retry_response = await asyncio.to_thread(
                _call_gemini_sync,
                prompt=retry_prompt,
                model_name=used_model,
                api_key=settings.gemini_api_key,
                client_factory=client_factory,
            )
            try:
                retry_analysis = _extract_lead_analysis(retry_response)
                retry_result = _analysis_to_triage(retry_analysis)
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                return TriagePipelineOutput(
                    result=retry_result,
                    source="gemini_retry",
                    log_status="warning",
                    log_detail=(
                        f"Initial Gemini ({used_model}) JSON failed validation "
                        f"({type(first_err).__name__}); automatic retry succeeded "
                        f"(urgency={retry_result.urgency})."
                    ),
                    duration_ms=elapsed_ms,
                )
            except (json.JSONDecodeError, ValidationError, ValueError) as retry_err:
                fallback = build_deterministic_triage(lead)
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                return TriagePipelineOutput(
                    result=fallback,
                    source="fallback_after_error",
                    log_status="warning",
                    log_detail=(
                        f"Gemini ({used_model}) JSON remained invalid after retry "
                        f"({type(retry_err).__name__}); recovered via deterministic fallback "
                        f"(urgency={fallback.urgency})."
                    ),
                    duration_ms=elapsed_ms,
                )
    except Exception as api_err:
        fallback = build_deterministic_triage(lead)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return TriagePipelineOutput(
            result=fallback,
            source="fallback_after_error",
            log_status="warning",
            log_detail=(
                f"Gemini API call failed ({type(api_err).__name__}: {api_err}); "
                f"recovered via deterministic fallback (urgency={fallback.urgency})."
            ),
            duration_ms=elapsed_ms,
        )
