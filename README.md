# AI Lead Triage & Internal Ops Automation

A full-stack, cross-app AI automation platform (**React + Vite + Tailwind**, **FastAPI**, **Google Gemini API (`google-genai`)**, **SQLite / PostgreSQL**, **Discord/Slack Webhooks**, and **Resend Email**) that ingests client inquiries from external apps like **Tally.so / Typeform / Zapier / n8n**, triages them with structured Gemini JSON, alerts teams on urgent leads, and dispatches real emails after human-in-the-loop approval.

## What This Automates

- **Cross-App Inbound Webhook Ingestion:** Accepts live payloads from **Tally.so**, **Typeform**, **Zapier / Make / n8n**, or the built-in test intake form (`POST /api/webhooks/inbound` and `POST /api/leads`), protected by an optional `WEBHOOK_SECRET`.
- **Structured AI Lead Triage:** Calls `google-genai` (`gemini-3.5-flash-lite` / `gemini-3.5-flash`) with schema-enforced `LeadAnalysis` JSON (`summary`, `urgency`, `estimated_timeline`, `drafted_reply`), automatic model failover + JSON retry, and deterministic Mock Fallback Mode if `GEMINI_API_KEY` is absent.
- **Urgency Escalation & Real Email Dispatch:** Automatically fires Discord/Slack webhooks on `High`-urgency leads and dispatches real outbound emails via **Resend** (with simulated fallback when `RESEND_API_KEY` is unset) while recording every step in `automation_logs`.

## Architecture Flow

```mermaid
flowchart LR
    EXT["External Apps\n(Tally.so / Typeform / Zapier / n8n)"] -->|POST /api/webhooks/inbound| API["FastAPI Pipeline\n(Pydantic + Secret Guard)"]
    UI["Built-in Demo Form\n(React + Tailwind)"] -->|POST /api/leads| API
    API --> AI{"GEMINI_API_KEY\nconfigured?"}
    AI -->|Yes| GEM["Google Gemini\n(LeadAnalysis JSON + Retry)"]
    AI -->|No / Error| MOCK["Deterministic Mock\nFallback Mode"]
    GEM --> DB["SQLite (Local) or\nNeon PostgreSQL (Cloud)"]
    MOCK --> DB
    DB -->|urgency == High| HOOK["Discord / Slack\nWebhook Alert"]
    HOOK --> OPS["Internal Ops Dashboard\n& Detail Drawer"]
    DB -->|Low / Medium| OPS
    OPS -->|POST /api/leads/:id/approve| MAIL["Resend Email API\n(or Simulated Log)"]
```

## Quick Start (Local)

### 1. Environment Configuration

Copy `.env.example` to `.env` in the repository root:

```powershell
Copy-Item .env.example .env
```

Optional environment variables in `.env`:
- `GEMINI_API_KEY` — enables **Gemini Live** (leave blank for **Mock Fallback Mode**).
- `DISCORD_WEBHOOK_URL` — Discord or Slack incoming webhook URL for `High`-urgency alerts.
- `RESEND_API_KEY` — enables **Resend Email Live** on Approve & Dispatch (leave blank for simulated email logs).
- `WEBHOOK_SECRET` — optional token protecting `POST /api/webhooks/inbound`.
- `DATABASE_URL` — optional PostgreSQL URL (e.g., Neon); leave blank to use local SQLite (`backend/leads.db`).

### 2. Run Backend + Tests (inside `backend/`)

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PYTHONPATH="."; .\.venv\Scripts\python.exe -m pytest tests\test_api.py -v
$env:PYTHONPATH="."; .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 3. Run Frontend (inside `frontend/`)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. (When `frontend/dist` is built via `npm run build`, FastAPI on port `8000` also serves the entire app as a single URL.)

## Free Cloud Deployment (Render + Neon + Tally + Discord + Resend)

This repository includes [Dockerfile](file:///c:/Users/ADMIN/SIGNIAWORKSPACE/for%20applying%20as%20ai%20automation%20online/Dockerfile) and [render.yaml](file:///c:/Users/ADMIN/SIGNIAWORKSPACE/for%20applying%20as%20ai%20automation%20online/render.yaml) for single-URL free deployment:

1. **Neon (Free Postgres):** Create a free project on neon.tech and copy the connection string (`DATABASE_URL`).
2. **Discord (Free Alert):** In a private Discord channel → *Edit Channel → Integrations → Webhooks → Copy Webhook URL* (`DISCORD_WEBHOOK_URL`).
3. **Resend (Free Email):** Create an API key on resend.com (`RESEND_API_KEY`). With the free onboarding sender `onboarding@resend.dev`, send test leads using your own Resend account email.
4. **Render (Free Web Service):** Push this repo to GitHub → Render Dashboard → *New → Web Service* (Docker runtime) → add `GEMINI_API_KEY`, `DATABASE_URL`, `DISCORD_WEBHOOK_URL`, `RESEND_API_KEY`, and `WEBHOOK_SECRET`.
5. **Tally.so (Free External Form):** Create a contact form with *Name*, *Work Email*, *Company*, *Message* → *Integrations → Webhooks* → paste `https://<your-render-app>.onrender.com/api/webhooks/inbound?token=<WEBHOOK_SECRET>`.
