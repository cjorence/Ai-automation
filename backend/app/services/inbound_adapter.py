"""Normalize inbound webhook payloads from Tally.so, Typeform, Zapier/Make/n8n, or JSON."""

from typing import Any
from pydantic import ValidationError

from app.schemas import LeadCreate


def _stringify_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return ", ".join(str(item).strip() for item in value if item is not None).strip()
    if isinstance(value, dict):
        return str(value.get("label") or value.get("text") or value.get("value") or "").strip()
    return str(value).strip()


def _map_label_to_field(label: str) -> str | None:
    lowered = label.strip().lower()
    if any(k in lowered for k in ("email", "e-mail")):
        return "client_email"
    if any(k in lowered for k in ("company", "organization", "business", "brand")):
        return "company"
    if any(k in lowered for k in ("message", "request", "project", "details", "inquiry", "help", "problem", "issue", "notes")):
        return "raw_message"
    if any(k in lowered for k in ("name", "contact", "sender")):
        return "client_name"
    return None


def _extract_from_tally(payload: dict[str, Any]) -> dict[str, str]:
    fields = payload.get("data", {}).get("fields", [])
    extracted: dict[str, str] = {}
    for item in fields:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or item.get("key") or "")
        mapped = _map_label_to_field(label)
        val = _stringify_value(item.get("value"))
        if mapped and val and not extracted.get(mapped):
            extracted[mapped] = val
    return extracted


def _extract_from_typeform(payload: dict[str, Any]) -> dict[str, str]:
    form_resp = payload.get("form_response", {})
    answers = form_resp.get("answers", [])
    defs = {
        f.get("id"): f.get("title", "")
        for f in form_resp.get("definition", {}).get("fields", [])
        if isinstance(f, dict) and f.get("id")
    }
    extracted: dict[str, str] = {}
    for ans in answers:
        if not isinstance(ans, dict):
            continue
        ans_type = ans.get("type", "")
        field_id = ans.get("field", {}).get("id")
        label = str(defs.get(field_id) or ans.get("field", {}).get("ref") or ans_type)
        mapped = _map_label_to_field(label)
        if not mapped and ans_type == "email":
            mapped = "client_email"
        val = _stringify_value(ans.get(ans_type) if ans_type else ans.get("text"))
        if mapped and val and not extracted.get(mapped):
            extracted[mapped] = val
    return extracted


def _extract_from_flat_json(payload: dict[str, Any]) -> dict[str, str]:
    alias_groups = {
        "client_name": ("client_name", "name", "full_name", "sender_name", "contact_name"),
        "client_email": ("client_email", "email", "work_email", "from_email", "sender_email"),
        "company": ("company", "company_name", "organization", "business"),
        "raw_message": ("raw_message", "message", "inquiry", "project_details", "description", "body", "text"),
    }
    extracted: dict[str, str] = {}
    lowered_map = {str(k).lower(): v for k, v in payload.items()}
    for target, aliases in alias_groups.items():
        for alias in aliases:
            if alias in lowered_map:
                val = _stringify_value(lowered_map[alias])
                if val:
                    extracted[target] = val
                    break
    return extracted


def parse_external_webhook(payload: dict[str, Any]) -> tuple[LeadCreate, str]:
    """Convert an external app webhook payload into a validated LeadCreate + source_channel."""
    if not isinstance(payload, dict):
        raise ValueError("Webhook payload must be a JSON object.")

    if payload.get("eventType") == "FORM_RESPONSE" and isinstance(payload.get("data"), dict):
        fields = _extract_from_tally(payload)
        source_channel = "tally_webhook"
    elif isinstance(payload.get("form_response"), dict):
        fields = _extract_from_typeform(payload)
        source_channel = "typeform_webhook"
    else:
        fields = _extract_from_flat_json(payload)
        explicit_source = _stringify_value(payload.get("source") or payload.get("provider"))
        source_channel = (
            explicit_source.lower().replace(" ", "_")[:40]
            if explicit_source
            else "external_webhook"
        )

    # Sensible default company when external form omits a separate company field
    if not fields.get("company") and fields.get("client_email") and "@" in fields["client_email"]:
        domain = fields["client_email"].split("@", 1)[1].split(".", 1)[0]
        if domain and domain not in {"gmail", "yahoo", "outlook", "hotmail", "icloud"}:
            fields["company"] = domain.capitalize()
        else:
            fields["company"] = "External Lead"

    try:
        lead = LeadCreate(**fields)
    except ValidationError as exc:
        raise ValueError(f"External webhook payload missing or invalid fields: {exc}") from exc

    return lead, source_channel
