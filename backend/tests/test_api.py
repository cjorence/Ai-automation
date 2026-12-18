"""API and automation pipeline tests for AI Lead Triage & Internal Ops Automation."""

from pathlib import Path
from types import SimpleNamespace
import json
import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.schemas import LeadAnalysis, LeadCreate
from app.services.ai_triage import run_ai_triage
from app.services.email_dispatch import dispatch_approved_email
from app.services.events import LeadEventBus
from app.services.webhook import dispatch_high_urgency_webhook


def _make_settings(
    tmp_path: Path,
    *,
    api_key: str = "",
    webhook_url: str = "",
    resend_api_key: str = "",
    webhook_secret: str = "",
) -> Settings:
    return Settings(
        gemini_api_key=api_key,
        gemini_model="gemini-3.5-flash-lite",
        discord_webhook_url=webhook_url,
        resend_api_key=resend_api_key,
        resend_from_email="AI Ops <onboarding@resend.dev>",
        webhook_secret=webhook_secret,
        public_form_url="",
        database_url="",
        database_path=str(tmp_path / "test_leads.db"),
        cors_origins=["http://localhost:5173"],
    )


def test_health_and_validation_rejects_bad_input(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        body = health.json()
        assert body["ai_mode"] == "mock"
        assert body["email_mode"] == "simulated"
        assert body["database_mode"] == "sqlite"

        bad_resp = client.post(
            "/api/leads",
            json={
                "client_name": "A",
                "client_email": "not-an-email",
                "company": "Acme",
                "raw_message": "too short",
            },
        )
        assert bad_resp.status_code == 422

    live_app = create_app(_make_settings(tmp_path, api_key="AIza-test-key", resend_api_key="re_123"))
    with TestClient(live_app) as live_client:
        live_health = live_client.get("/api/health").json()
        assert live_health["ai_mode"] == "gemini"
        assert live_health["email_mode"] == "resend"


def test_mock_pipeline_high_urgency_and_approve_flow(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    with TestClient(app) as client:
        create_resp = client.post(
            "/api/leads",
            json={
                "client_name": "Elena Vance",
                "client_email": "elena@northstarops.io",
                "company": "Northstar Ops",
                "raw_message": (
                    "URGENT: Our HubSpot-to-Slack lead routing automation is down and we are "
                    "losing leads today. We need an emergency fix ASAP before tomorrow's launch."
                ),
            },
        )
        assert create_resp.status_code == 201
        lead = create_resp.json()
        assert lead["urgency"] == "High"
        assert lead["category"] == "Outage & Hotfix"
        assert lead["assigned_team"] == "Engineering Ops"
        assert lead["status"] == "New"
        assert lead["source_channel"] == "web_form"
        assert lead["triage_source"] == "mock"
        assert lead["webhook_status"] == "skipped_no_url"
        assert [log["step"] for log in lead["logs"]] == [
            "Form Received",
            "Gemini Parsed",
            "Webhook Fired",
        ]

        edited_reply = "Hi Elena,\n\nJumping on a call in 15 minutes to restore your HubSpot routing."
        approve_resp = client.post(
            f"/api/leads/{lead['id']}/approve",
            json={"drafted_reply": edited_reply},
        )
        assert approve_resp.status_code == 200
        approved = approve_resp.json()
        assert approved["status"] == "Approved"
        assert approved["drafted_reply"] == edited_reply
        assert approved["logs"][-1]["step"] == "Email Dispatched"
        assert approved["logs"][-1]["status"] == "success"

        conflict_resp = client.post(f"/api/leads/{lead['id']}/approve", json={})
        assert conflict_resp.status_code == 409

        metrics = client.get("/api/metrics").json()
        assert metrics["total_leads"] == 1
        assert metrics["high_urgency_count"] == 1
        assert metrics["approved_count"] == 1
        assert metrics["time_saved_minutes"] == 15


def test_external_tally_webhook_and_secret_guard(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path, webhook_secret="top-secret-123"))
    tally_payload = {
        "eventId": "evt_123",
        "eventType": "FORM_RESPONSE",
        "data": {
            "fields": [
                {"key": "q1", "label": "Your Name", "value": "Noah Kim"},
                {"key": "q2", "label": "Work Email", "value": "noah@pulsegrid.io"},
                {"key": "q3", "label": "Company", "value": "PulseGrid"},
                {
                    "key": "q4",
                    "label": "How can we help?",
                    "value": "URGENT outage on our Zapier CRM webhook today, losing leads ASAP.",
                },
            ]
        },
    }

    with TestClient(app) as client:
        unauth = client.post("/api/webhooks/inbound", json=tally_payload)
        assert unauth.status_code == 401

        bad_payload = client.post(
            "/api/webhooks/inbound?token=top-secret-123",
            json={"hello": "world"},
        )
        assert bad_payload.status_code == 422

        ok = client.post(
            "/api/webhooks/inbound?token=top-secret-123",
            json=tally_payload,
        )
        assert ok.status_code == 202
        created_id = ok.json()["id"]
        lead = client.get(f"/api/leads/{created_id}").json()
        assert lead["source_channel"] == "tally_webhook"
        assert lead["client_name"] == "Noah Kim"
        assert lead["client_email"] == "noah@pulsegrid.io"
        assert lead["company"] == "PulseGrid"
        assert lead["urgency"] == "High"
        assert [log["step"] for log in lead["logs"]] == [
            "Form Received",
            "Gemini Parsed",
            "Webhook Fired",
        ]


def test_list_filters_and_reject_flow(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    with TestClient(app) as client:
        created = client.post(
            "/api/leads",
            json={
                "client_name": "Marco Diaz",
                "client_email": "  MARCO@CalmStudio.co  ",
                "company": "Calm Studio",
                "raw_message": "Just exploring options for a simple portfolio site sometime next quarter.",
            },
        )
        assert created.status_code == 201
        assert created.json()["client_email"] == "marco@calmstudio.co"

        leads = client.get("/api/leads", params={"urgency": "Low", "search": "Calm"}).json()
        assert len(leads) == 1
        lead_id = leads[0]["id"]

        rej = client.post(f"/api/leads/{lead_id}/reject", json={"reason": "Out of scope"})
        assert rej.status_code == 200
        assert rej.json()["status"] == "Rejected"
        assert rej.json()["logs"][-1]["step"] == "Lead Rejected"

        double_rej = client.post(f"/api/leads/{lead_id}/reject", json={})
        assert double_rej.status_code == 409


@pytest.mark.anyio
async def test_gemini_structured_output_retry_and_fallback(tmp_path: Path) -> None:
    lead = LeadCreate(
        client_name="Priya Nair",
        client_email="priya@finflow.ai",
        company="FinFlow AI",
        raw_message="Need an automated invoice reconciliation workflow connecting Stripe and Xero this week.",
    )
    settings = _make_settings(tmp_path, api_key="AIza-test-key")

    captured_calls = []

    class FakeModelsSuccess:
        def generate_content(self, *, model, contents, config):
            captured_calls.append({"model": model, "contents": contents, "config": config})
            parsed = LeadAnalysis(
                summary="FinFlow AI needs a Stripe-to-Xero invoice reconciliation workflow this week.",
                urgency="High",
                category="API & Workflow Automation",
                assigned_team="Automation Architects",
                estimated_timeline="5-7 days",
                drafted_reply="Hi Priya, thanks for reaching out to FinFlow AI. Let's scope your Stripe-to-Xero sync today.",
            )
            return SimpleNamespace(parsed=parsed, text=parsed.model_dump_json())

    outcome_ok = await run_ai_triage(
        lead,
        settings,
        client_factory=lambda: SimpleNamespace(models=FakeModelsSuccess()),
    )
    assert outcome_ok.source == "gemini"
    assert outcome_ok.log_status == "success"
    assert outcome_ok.result.ai_summary.startswith("FinFlow AI")
    assert outcome_ok.result.urgency == "High"
    assert captured_calls[0]["model"] == "gemini-3.5-flash-lite"
    assert captured_calls[0]["config"].response_mime_type == "application/json"
    assert captured_calls[0]["config"].response_schema is LeadAnalysis

    retry_attempts = 0

    class FakeModelsRetry:
        def generate_content(self, *, model, contents, config):
            nonlocal retry_attempts
            retry_attempts += 1
            if retry_attempts == 1:
                return SimpleNamespace(parsed=None, text="{bad json")
            valid_json = json.dumps(
                {
                    "summary": "FinFlow AI needs a Stripe-to-Xero invoice reconciliation workflow this week.",
                    "urgency": "High",
                    "category": "API & Workflow Automation",
                    "assigned_team": "Automation Architects",
                    "estimated_timeline": "5-7 days",
                    "drafted_reply": "Hi Priya, thanks for reaching out to FinFlow AI. Let's scope your Stripe-to-Xero sync today.",
                }
            )
            return SimpleNamespace(parsed=None, text=valid_json)

    outcome_retry = await run_ai_triage(
        lead,
        settings,
        client_factory=lambda: SimpleNamespace(models=FakeModelsRetry()),
    )
    assert retry_attempts == 2
    assert outcome_retry.source == "gemini_retry"
    assert outcome_retry.log_status == "warning"
    assert outcome_retry.result.urgency == "High"

    class FakeModelsAlwaysBad:
        def generate_content(self, *, model, contents, config):
            return SimpleNamespace(parsed=None, text="not json")

    outcome_fallback = await run_ai_triage(
        lead,
        settings,
        client_factory=lambda: SimpleNamespace(models=FakeModelsAlwaysBad()),
    )
    assert outcome_fallback.source == "fallback_after_error"
    assert outcome_fallback.log_status == "warning"
    assert outcome_fallback.result.urgency in {"Low", "Medium", "High"}


@pytest.mark.anyio
async def test_webhook_and_resend_email_dispatch(tmp_path: Path) -> None:
    lead = LeadCreate(
        client_name="Samira Chen",
        client_email="samira@vectordata.io",
        company="VectorData",
        raw_message="URGENT outage in our CRM webhook pipeline right now, losing leads ASAP.",
    )
    settings = _make_settings(
        tmp_path,
        webhook_url="https://discord.com/api/webhooks/123/abc",
        resend_api_key="re_live_mock",
    )
    triage = (await run_ai_triage(lead, settings)).result

    captured = {}

    def ok_webhook(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(204)

    async with httpx.AsyncClient(transport=httpx.MockTransport(ok_webhook)) as ok_client:
        ok_res = await dispatch_high_urgency_webhook(
            lead_id=42,
            client_name=lead.client_name,
            client_email=str(lead.client_email),
            company=lead.company,
            triage=triage,
            settings=settings,
            http_client=ok_client,
        )
    assert ok_res.webhook_status == "sent"
    assert ok_res.log_status == "success"
    assert "embeds" in captured["body"]

    def ok_resend(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "re_msg_987"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(ok_resend)) as resend_client:
        receipt = await dispatch_approved_email(
            lead_id=42,
            client_email=str(lead.client_email),
            company=lead.company,
            body_text="Hi Samira, fixing now.",
            settings=settings,
            http_client=resend_client,
        )
    assert receipt.mode == "resend"
    assert receipt.message_id == "re_msg_987"


def test_sse_event_bus_broadcast_and_cleanup() -> None:
    bus = LeadEventBus()
    q1 = bus.subscribe()
    q2 = bus.subscribe()
    bus.publish("lead_created", 101)
    frame1 = q1.get_nowait()
    frame2 = q2.get_nowait()
    assert frame1.startswith("event: lead_created\n")
    assert '"lead_id": 101' in frame1
    assert frame1 == frame2

    bus.unsubscribe(q1)
    bus.publish("lead_updated", 101)
    assert q1.empty()
    assert '"event": "lead_updated"' in q2.get_nowait()
