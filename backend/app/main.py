"""FastAPI application for AI Lead Triage & Internal Ops Automation."""

import asyncio
from contextlib import asynccontextmanager
import hmac
from pathlib import Path
import time
from typing import Any, Optional
from fastapi import BackgroundTasks, Body, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.database import fetch_logs_for_lead, get_connection, init_db, insert_log, utc_now_iso
from app.schemas import (
    ApproveLeadRequest,
    LeadCreate,
    LeadOut,
    LeadStatus,
    MetricsOut,
    RejectLeadRequest,
    UrgencyLevel,
)
from app.services.ai_triage import run_ai_triage
from app.services.email_dispatch import dispatch_approved_email
from app.services.events import LeadEventBus
from app.services.inbound_adapter import parse_external_webhook
from app.services.webhook import dispatch_high_urgency_webhook

MINUTES_SAVED_PER_TRIAGED_LEAD = 15
FRONTEND_DIST_DIR = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


def _row_to_lead_out(row: dict, logs: list[dict]) -> LeadOut:
    data = dict(row)
    data["logs"] = logs
    return LeadOut(**data)


async def _create_pending_lead(
    payload: LeadCreate,
    *,
    source_channel: str,
    settings: Settings,
    event_bus: Optional[LeadEventBus] = None,
) -> LeadOut:
    """Persist an incoming lead immediately so external webhooks never time out."""
    now = utc_now_iso()
    with get_connection(settings) as db:
        lead_id = db.execute_insert(
            """
            INSERT INTO leads (
                client_name, client_email, company, raw_message,
                ai_summary, urgency, category, assigned_team, estimated_timeline, drafted_reply,
                status, source_channel, triage_source, webhook_status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, 'Medium', 'General Inquiry', 'Solutions Sales', 'Pending review', ?, 'New', ?, 'processing', 'pending', ?, ?)
            """,
            (
                payload.client_name,
                str(payload.client_email),
                payload.company,
                payload.raw_message,
                f"Processing inquiry from {payload.company}...",
                f"Hi {payload.client_name.split()[0]},\n\nThank you for reaching out. Our team is reviewing your inquiry.",
                source_channel,
                now,
                now,
            ),
        )
        origin_label = (
            f"external webhook ({source_channel})"
            if source_channel != "web_form"
            else "built-in intake form"
        )
        insert_log(
            db,
            lead_id=lead_id,
            step="Form Received",
            status="success",
            detail=f"Validated submission via {origin_label} from {payload.client_name} ({payload.company}).",
            duration_ms=1,
        )
        db.commit()
        row = db.fetchone("SELECT * FROM leads WHERE id = ?", (lead_id,))
        logs = fetch_logs_for_lead(db, lead_id)
        assert row is not None
        if event_bus is not None:
            event_bus.publish("lead_created", lead_id)
        return _row_to_lead_out(row, logs)


async def _finalize_lead_triage_background(
    lead_id: int,
    payload: LeadCreate,
    *,
    settings: Settings,
    event_bus: Optional[LeadEventBus] = None,
) -> None:
    """Run AI triage and Discord/Slack notification asynchronously after webhook ACK."""
    triage_output = await run_ai_triage(payload, settings)
    triage = triage_output.result

    with get_connection(settings) as db:
        db.execute(
            """
            UPDATE leads
            SET ai_summary = ?, urgency = ?, category = ?, assigned_team = ?,
                estimated_timeline = ?, drafted_reply = ?, triage_source = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                triage.ai_summary,
                triage.urgency,
                triage.category,
                triage.assigned_team,
                triage.estimated_timeline,
                triage.drafted_reply,
                triage_output.source,
                utc_now_iso(),
                lead_id,
            ),
        )
        insert_log(
            db,
            lead_id=lead_id,
            step="Gemini Parsed",
            status=triage_output.log_status,
            detail=triage_output.log_detail,
            duration_ms=triage_output.duration_ms,
        )
        db.commit()

    webhook_outcome = await dispatch_high_urgency_webhook(
        lead_id=lead_id,
        client_name=payload.client_name,
        client_email=str(payload.client_email),
        company=payload.company,
        triage=triage,
        settings=settings,
    )

    with get_connection(settings) as db:
        db.execute(
            "UPDATE leads SET webhook_status = ?, updated_at = ? WHERE id = ?",
            (webhook_outcome.webhook_status, utc_now_iso(), lead_id),
        )
        insert_log(
            db,
            lead_id=lead_id,
            step="Webhook Fired",
            status=webhook_outcome.log_status,
            detail=webhook_outcome.log_detail,
            duration_ms=webhook_outcome.duration_ms,
        )
        db.commit()

    if event_bus is not None:
        event_bus.publish("lead_updated", lead_id)


async def _ingest_lead_pipeline(
    payload: LeadCreate,
    *,
    source_channel: str,
    settings: Settings,
    event_bus: Optional[LeadEventBus] = None,
) -> LeadOut:
    """Shared automation pipeline for both built-in form and external app webhooks."""
    received_start = time.perf_counter()
    triage_output = await run_ai_triage(payload, settings)
    triage = triage_output.result
    now = utc_now_iso()

    with get_connection(settings) as db:
        lead_id = db.execute_insert(
            """
            INSERT INTO leads (
                client_name, client_email, company, raw_message,
                ai_summary, urgency, category, assigned_team, estimated_timeline, drafted_reply,
                status, source_channel, triage_source, webhook_status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'New', ?, ?, 'pending', ?, ?)
            """,
            (
                payload.client_name,
                str(payload.client_email),
                payload.company,
                payload.raw_message,
                triage.ai_summary,
                triage.urgency,
                triage.category,
                triage.assigned_team,
                triage.estimated_timeline,
                triage.drafted_reply,
                source_channel,
                triage_output.source,
                now,
                now,
            ),
        )
        received_ms = max(1, int((time.perf_counter() - received_start) * 1000))

        origin_label = (
            f"external webhook ({source_channel})"
            if source_channel != "web_form"
            else "built-in intake form"
        )
        insert_log(
            db,
            lead_id=lead_id,
            step="Form Received",
            status="success",
            detail=f"Validated submission via {origin_label} from {payload.client_name} ({payload.company}).",
            duration_ms=1,
        )
        insert_log(
            db,
            lead_id=lead_id,
            step="Gemini Parsed",
            status=triage_output.log_status,
            detail=triage_output.log_detail,
            duration_ms=triage_output.duration_ms or received_ms,
        )
        db.commit()

    webhook_outcome = await dispatch_high_urgency_webhook(
        lead_id=lead_id,
        client_name=payload.client_name,
        client_email=str(payload.client_email),
        company=payload.company,
        triage=triage,
        settings=settings,
    )

    with get_connection(settings) as db:
        db.execute(
            "UPDATE leads SET webhook_status = ?, updated_at = ? WHERE id = ?",
            (webhook_outcome.webhook_status, utc_now_iso(), lead_id),
        )
        insert_log(
            db,
            lead_id=lead_id,
            step="Webhook Fired",
            status=webhook_outcome.log_status,
            detail=webhook_outcome.log_detail,
            duration_ms=webhook_outcome.duration_ms,
        )
        db.commit()
        row = db.fetchone("SELECT * FROM leads WHERE id = ?", (lead_id,))
        logs = fetch_logs_for_lead(db, lead_id)
        assert row is not None
        if event_bus is not None:
            event_bus.publish("lead_created", lead_id)
        return _row_to_lead_out(row, logs)


def create_app(custom_settings: Optional[Settings] = None) -> FastAPI:
    """Application factory so tests can inject isolated SQLite paths and settings."""
    settings = custom_settings or get_settings()
    event_bus = LeadEventBus()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db(settings)
        yield

    app = FastAPI(
        title="AI Lead Triage & Internal Ops Automation API",
        version="1.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health_check() -> dict:
        init_db(settings)
        return {
            "status": "ok",
            "ai_mode": "gemini" if settings.ai_live_enabled else "mock",
            "gemini_model": settings.gemini_model,
            "webhook_configured": settings.webhook_configured,
            "email_mode": "resend" if settings.resend_enabled else "simulated",
            "database_mode": "postgres" if settings.use_postgres else "sqlite",
            "webhook_secret_required": bool(settings.webhook_secret),
            "public_form_url": settings.public_form_url,
        }

    @app.get("/api/events")
    async def stream_lead_events(request: Request) -> StreamingResponse:
        queue = event_bus.subscribe()

        async def event_generator():
            try:
                yield ": connected\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        frame = await asyncio.wait_for(queue.get(), timeout=20.0)
                        yield frame
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            except asyncio.CancelledError:
                pass
            finally:
                event_bus.unsubscribe(queue)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/api/metrics", response_model=MetricsOut)
    def get_metrics() -> MetricsOut:
        with get_connection(settings) as db:
            row = db.fetchone(
                """
                SELECT
                    COUNT(*) AS total_leads,
                    COALESCE(SUM(CASE WHEN urgency = 'High' THEN 1 ELSE 0 END), 0) AS high_urgency_count,
                    COALESCE(SUM(CASE WHEN status = 'New' THEN 1 ELSE 0 END), 0) AS new_count,
                    COALESCE(SUM(CASE WHEN status = 'Approved' THEN 1 ELSE 0 END), 0) AS approved_count,
                    COALESCE(SUM(CASE WHEN status = 'Rejected' THEN 1 ELSE 0 END), 0) AS rejected_count
                FROM leads
                """
            )
        assert row is not None
        total = int(row["total_leads"])
        return MetricsOut(
            total_leads=total,
            high_urgency_count=int(row["high_urgency_count"]),
            new_count=int(row["new_count"]),
            approved_count=int(row["approved_count"]),
            rejected_count=int(row["rejected_count"]),
            time_saved_minutes=total * MINUTES_SAVED_PER_TRIAGED_LEAD,
        )

    @app.get("/api/leads", response_model=list[LeadOut])
    def list_leads(
        status: Optional[LeadStatus] = Query(default=None),
        urgency: Optional[UrgencyLevel] = Query(default=None),
        search: Optional[str] = Query(default=None, max_length=120),
    ) -> list[LeadOut]:
        clauses: list[str] = []
        params: list[str] = []

        if status:
            clauses.append("status = ?")
            params.append(status)
        if urgency:
            clauses.append("urgency = ?")
            params.append(urgency)
        if search and search.strip():
            term = f"%{search.strip().lower()}%"
            clauses.append(
                "(LOWER(client_name) LIKE ? OR LOWER(company) LIKE ? OR LOWER(ai_summary) LIKE ?)"
            )
            params.extend([term, term, term])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"SELECT * FROM leads {where_sql} ORDER BY id DESC"

        with get_connection(settings) as db:
            rows = db.fetchall(query, params)
            return [
                _row_to_lead_out(row, fetch_logs_for_lead(db, row["id"]))
                for row in rows
            ]

    @app.get("/api/leads/{lead_id}", response_model=LeadOut)
    def get_lead(lead_id: int) -> LeadOut:
        with get_connection(settings) as db:
            row = db.fetchone("SELECT * FROM leads WHERE id = ?", (lead_id,))
            if not row:
                raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found.")
            logs = fetch_logs_for_lead(db, lead_id)
            return _row_to_lead_out(row, logs)

    @app.post("/api/leads", response_model=LeadOut, status_code=201)
    async def create_lead(payload: LeadCreate) -> LeadOut:
        return await _ingest_lead_pipeline(
            payload,
            source_channel="web_form",
            settings=settings,
            event_bus=event_bus,
        )

    @app.post("/api/webhooks/inbound", response_model=LeadOut, status_code=202)
    async def inbound_webhook(
        background_tasks: BackgroundTasks,
        payload: dict[str, Any] = Body(...),
        token: Optional[str] = Query(default=None),
        x_webhook_secret: Optional[str] = Header(default=None),
    ) -> LeadOut:
        if settings.webhook_secret:
            supplied = (x_webhook_secret or token or "").strip()
            if not supplied or not hmac.compare_digest(supplied, settings.webhook_secret):
                raise HTTPException(status_code=401, detail="Invalid or missing webhook secret.")

        try:
            lead_payload, source_channel = parse_external_webhook(payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        created = await _create_pending_lead(
            lead_payload,
            source_channel=source_channel,
            settings=settings,
            event_bus=event_bus,
        )
        background_tasks.add_task(
            _finalize_lead_triage_background,
            created.id,
            lead_payload,
            settings=settings,
            event_bus=event_bus,
        )
        return created

    @app.post("/api/leads/{lead_id}/approve", response_model=LeadOut)
    async def approve_lead(lead_id: int, payload: ApproveLeadRequest | None = None) -> LeadOut:
        with get_connection(settings) as db:
            row = db.fetchone("SELECT * FROM leads WHERE id = ?", (lead_id,))
            if not row:
                raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found.")
            if row["status"] == "Approved":
                raise HTTPException(status_code=409, detail="Lead has already been approved and dispatched.")

            final_reply = (
                payload.drafted_reply
                if payload and payload.drafted_reply is not None
                else row["drafted_reply"]
            )
            client_email = row["client_email"]
            company = row["company"]

        started = time.perf_counter()
        try:
            receipt = await dispatch_approved_email(
                lead_id=lead_id,
                client_email=client_email,
                company=company,
                body_text=final_reply,
                settings=settings,
            )
        except RuntimeError as exc:
            elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))
            with get_connection(settings) as db:
                insert_log(
                    db,
                    lead_id=lead_id,
                    step="Email Dispatched",
                    status="error",
                    detail=str(exc),
                    duration_ms=elapsed_ms,
                )
                db.commit()
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))
        with get_connection(settings) as db:
            db.execute(
                """
                UPDATE leads
                SET status = 'Approved', drafted_reply = ?, updated_at = ?
                WHERE id = ?
                """,
                (final_reply, utc_now_iso(), lead_id),
            )
            insert_log(
                db,
                lead_id=lead_id,
                step="Email Dispatched",
                status="success",
                detail=receipt.detail,
                duration_ms=elapsed_ms,
            )
            db.commit()
            updated = db.fetchone("SELECT * FROM leads WHERE id = ?", (lead_id,))
            assert updated is not None
            logs = fetch_logs_for_lead(db, lead_id)
            event_bus.publish("lead_updated", lead_id)
            return _row_to_lead_out(updated, logs)

    @app.post("/api/leads/{lead_id}/reject", response_model=LeadOut)
    def reject_lead(lead_id: int, payload: RejectLeadRequest | None = None) -> LeadOut:
        with get_connection(settings) as db:
            row = db.fetchone("SELECT * FROM leads WHERE id = ?", (lead_id,))
            if not row:
                raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found.")
            if row["status"] == "Approved":
                raise HTTPException(status_code=409, detail="Approved leads cannot be rejected.")
            if row["status"] == "Rejected":
                raise HTTPException(status_code=409, detail="Lead has already been rejected.")

            now = utc_now_iso()
            db.execute(
                "UPDATE leads SET status = 'Rejected', updated_at = ? WHERE id = ?",
                (now, lead_id),
            )
            reason = payload.reason.strip() if payload and payload.reason else "Archived by ops reviewer."
            insert_log(
                db,
                lead_id=lead_id,
                step="Lead Rejected",
                status="skipped",
                detail=reason,
                duration_ms=1,
            )
            db.commit()
            updated = db.fetchone("SELECT * FROM leads WHERE id = ?", (lead_id,))
            assert updated is not None
            logs = fetch_logs_for_lead(db, lead_id)
            event_bus.publish("lead_updated", lead_id)
            return _row_to_lead_out(updated, logs)

    # Serve built React SPA when frontend/dist exists (single-URL Render/Docker deploy)
    if FRONTEND_DIST_DIR.is_dir():
        assets_dir = FRONTEND_DIST_DIR / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API endpoint not found.")
            candidate = (FRONTEND_DIST_DIR / full_path).resolve()
            if (
                full_path
                and candidate.is_file()
                and candidate.is_relative_to(FRONTEND_DIST_DIR.resolve())
            ):
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST_DIR / "index.html")

    return app


app = create_app()
