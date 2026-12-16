"""Pydantic request, response, and AI structured-output schemas."""

from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator

UrgencyLevel = Literal["Low", "Medium", "High"]
LeadStatus = Literal["New", "Approved", "Rejected"]
LogStatus = Literal["success", "warning", "error", "skipped"]
LeadCategory = Literal[
    "Outage & Hotfix",
    "API & Workflow Automation",
    "Website & App Build",
    "General Inquiry",
]
AssignedTeam = Literal[
    "Engineering Ops",
    "Automation Architects",
    "Product Studio",
    "Solutions Sales",
]


def _strip_and_require(value: str, field_label: str, min_len: int = 1) -> str:
    cleaned = " ".join(value.strip().split()) if "\n" not in value else value.strip()
    if len(cleaned) < min_len:
        raise ValueError(f"{field_label} must be at least {min_len} characters.")
    return cleaned


class LeadCreate(BaseModel):
    """Incoming lead submission payload from the Client Intake Form."""

    client_name: str = Field(..., min_length=2, max_length=120)
    client_email: EmailStr
    company: str = Field(..., min_length=2, max_length=120)
    raw_message: str = Field(..., min_length=10, max_length=4000)

    @field_validator("client_email", mode="before")
    @classmethod
    def clean_email(cls, v: object) -> object:
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("client_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return _strip_and_require(v, "Client name", 2)

    @field_validator("company")
    @classmethod
    def clean_company(cls, v: str) -> str:
        return _strip_and_require(v, "Company", 2)

    @field_validator("raw_message")
    @classmethod
    def clean_message(cls, v: str) -> str:
        return _strip_and_require(v, "Inquiry message", 10)


class LeadAnalysis(BaseModel):
    """Structured JSON schema enforced on Gemini generate_content output."""

    summary: str = Field(..., min_length=10, max_length=500)
    urgency: UrgencyLevel
    category: LeadCategory
    assigned_team: AssignedTeam
    estimated_timeline: str = Field(..., min_length=3, max_length=120)
    drafted_reply: str = Field(..., min_length=20, max_length=3000)

    @field_validator("summary", "estimated_timeline", "drafted_reply")
    @classmethod
    def clean_analysis_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("AI output fields cannot be blank.")
        return cleaned


class TriageResult(BaseModel):
    """Internal normalized triage payload stored in SQLite or returned by mock fallback."""

    ai_summary: str = Field(..., min_length=10, max_length=500)
    urgency: UrgencyLevel
    category: LeadCategory = "General Inquiry"
    assigned_team: AssignedTeam = "Solutions Sales"
    estimated_timeline: str = Field(..., min_length=3, max_length=120)
    drafted_reply: str = Field(..., min_length=20, max_length=3000)

    @field_validator("ai_summary", "estimated_timeline", "drafted_reply")
    @classmethod
    def clean_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("AI output fields cannot be blank.")
        return cleaned


class ApproveLeadRequest(BaseModel):
    """Payload for approving and dispatching a drafted response."""

    drafted_reply: Optional[str] = Field(default=None, max_length=3000)

    @field_validator("drafted_reply")
    @classmethod
    def clean_optional_reply(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if len(cleaned) < 10:
            raise ValueError("Edited reply must be at least 10 characters.")
        return cleaned


class RejectLeadRequest(BaseModel):
    """Optional reason when marking a lead rejected."""

    reason: Optional[str] = Field(default=None, max_length=400)


class AutomationLogOut(BaseModel):
    """Single step in the lead's automation activity log."""

    id: int
    lead_id: int
    step: str
    status: LogStatus
    detail: str
    duration_ms: int
    created_at: str


class LeadOut(BaseModel):
    """Serialized lead record returned to the frontend."""

    id: int
    client_name: str
    client_email: str
    company: str
    raw_message: str
    ai_summary: str
    urgency: UrgencyLevel
    category: str = "General Inquiry"
    assigned_team: str = "Solutions Sales"
    estimated_timeline: str
    drafted_reply: str
    status: LeadStatus
    source_channel: str = "web_form"
    triage_source: str
    webhook_status: str
    created_at: str
    updated_at: str
    logs: list[AutomationLogOut] = Field(default_factory=list)


class MetricsOut(BaseModel):
    """Dashboard summary metrics."""

    total_leads: int
    high_urgency_count: int
    new_count: int
    approved_count: int
    rejected_count: int
    time_saved_minutes: int
