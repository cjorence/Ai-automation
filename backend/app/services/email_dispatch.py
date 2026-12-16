"""Outbound email dispatch service supporting live Resend API and simulated fallback."""

from dataclasses import dataclass
import uuid
import httpx

from app.config import Settings

RESEND_EMAILS_URL = "https://api.resend.com/emails"


@dataclass
class EmailDispatchReceipt:
    """Result of dispatching an approved lead response."""

    mode: str  # "resend" | "simulated"
    message_id: str
    recipient: str
    subject: str
    detail: str


async def dispatch_approved_email(
    *,
    lead_id: int,
    client_email: str,
    company: str,
    body_text: str,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> EmailDispatchReceipt:
    """Send a real email via Resend API when RESEND_API_KEY is set, else simulate."""
    subject = f"Re: Automation & System Inquiry for {company} (Ref #{lead_id})"

    if not settings.resend_enabled:
        message_id = f"sim_{uuid.uuid4().hex[:12]}"
        return EmailDispatchReceipt(
            mode="simulated",
            message_id=message_id,
            recipient=client_email,
            subject=subject,
            detail=(
                f"Simulated email dispatched to {client_email} "
                f"(message_id={message_id}; set RESEND_API_KEY for real delivery)."
            ),
        )

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient()
    try:
        response = await client.post(
            RESEND_EMAILS_URL,
            headers={
                "Authorization": f"Bearer {settings.resend_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "from": settings.resend_from_email,
                "to": [client_email],
                "subject": subject,
                "text": body_text,
            },
            timeout=15.0,
        )
        if 200 <= response.status_code < 300:
            data = response.json()
            email_id = str(data.get("id") or f"resend_{uuid.uuid4().hex[:10]}")
            return EmailDispatchReceipt(
                mode="resend",
                message_id=email_id,
                recipient=client_email,
                subject=subject,
                detail=f"Real email delivered via Resend to {client_email} (id={email_id}).",
            )

        try:
            err_msg = response.json().get("message") or response.text
        except Exception:
            err_msg = response.text
        raise RuntimeError(f"Resend API error (HTTP {response.status_code}): {err_msg}")
    finally:
        if owns_client:
            await client.aclose()
