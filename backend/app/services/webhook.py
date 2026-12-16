"""Outgoing webhook dispatcher (Discord & Slack compatible) for High-urgency leads."""

from dataclasses import dataclass
import time
import httpx

from app.config import Settings
from app.schemas import TriageResult


@dataclass
class WebhookOutcome:
    """Result of an outgoing high-urgency alert attempt."""

    webhook_status: str  # "not_required" | "skipped_no_url" | "sent" | "failed"
    log_status: str      # "skipped" | "success" | "error"
    log_detail: str
    duration_ms: int


def _build_webhook_payload(
    *,
    webhook_url: str,
    lead_id: int,
    client_name: str,
    client_email: str,
    company: str,
    triage: TriageResult,
) -> dict:
    """Format an alert payload compatible with Slack or Discord webhooks."""
    if "hooks.slack.com" in webhook_url.lower():
        return {
            "text": (
                f":rotating_light: *High-Urgency Lead #{lead_id}* — *{company}* ({client_name})\n"
                f"• *Category:* {triage.category} | *Routed To:* {triage.assigned_team}\n"
                f"• *Email:* {client_email}\n"
                f"• *Timeline:* {triage.estimated_timeline}\n"
                f"• *Summary:* {triage.ai_summary}"
            )
        }

    return {
        "content": f"🚨 **High-Urgency Lead #{lead_id}** from **{company}** ({triage.assigned_team})",
        "embeds": [
            {
                "title": f"{client_name} — {company}",
                "color": 15158332,
                "description": triage.ai_summary,
                "fields": [
                    {"name": "Urgency", "value": triage.urgency, "inline": True},
                    {"name": "Category", "value": triage.category, "inline": True},
                    {"name": "Assigned Team", "value": triage.assigned_team, "inline": True},
                    {"name": "Est. Timeline", "value": triage.estimated_timeline, "inline": True},
                    {"name": "Client Email", "value": client_email, "inline": False},
                ],
            }
        ],
    }


async def dispatch_high_urgency_webhook(
    *,
    lead_id: int,
    client_name: str,
    client_email: str,
    company: str,
    triage: TriageResult,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> WebhookOutcome:
    """Send an outgoing webhook only when urgency == 'High'."""
    if triage.urgency != "High":
        return WebhookOutcome(
            webhook_status="not_required",
            log_status="skipped",
            log_detail=f"Urgency is {triage.urgency}; outgoing escalation webhook not required.",
            duration_ms=0,
        )

    if not settings.webhook_configured:
        return WebhookOutcome(
            webhook_status="skipped_no_url",
            log_status="skipped",
            log_detail=(
                "High urgency detected; webhook skipped because DISCORD_WEBHOOK_URL is not configured."
            ),
            duration_ms=0,
        )

    started = time.perf_counter()
    payload = _build_webhook_payload(
        webhook_url=settings.discord_webhook_url,
        lead_id=lead_id,
        client_name=client_name,
        client_email=client_email,
        company=company,
        triage=triage,
    )

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient()
    try:
        response = await client.post(
            settings.discord_webhook_url,
            json=payload,
            timeout=10.0,
        )
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        if 200 <= response.status_code < 300:
            return WebhookOutcome(
                webhook_status="sent",
                log_status="success",
                log_detail=f"Outgoing webhook delivered successfully (HTTP {response.status_code}).",
                duration_ms=elapsed_ms,
            )
        return WebhookOutcome(
            webhook_status="failed",
            log_status="error",
            log_detail=f"Outgoing webhook returned HTTP {response.status_code}.",
            duration_ms=elapsed_ms,
        )
    except httpx.HTTPError as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return WebhookOutcome(
            webhook_status="failed",
            log_status="error",
            log_detail=f"Outgoing webhook request error: {type(exc).__name__}: {exc}",
            duration_ms=elapsed_ms,
        )
    finally:
        if owns_client:
            await client.aclose()
