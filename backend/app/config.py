"""Application settings loaded from environment variables."""

from dataclasses import dataclass
from pathlib import Path
import os
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent

# Load .env from repo root first, then backend/.env if present
load_dotenv(ROOT_DIR / ".env")
load_dotenv(BASE_DIR / ".env", override=True)


@dataclass(frozen=True)
class Settings:
    """Runtime configuration for the AI Lead Triage API."""

    gemini_api_key: str
    gemini_model: str
    discord_webhook_url: str
    resend_api_key: str
    resend_from_email: str
    webhook_secret: str
    public_form_url: str
    database_url: str
    database_path: str
    cors_origins: list[str]
    request_timeout_seconds: float = 20.0

    @property
    def ai_live_enabled(self) -> bool:
        """Return True when a real Gemini API key appears configured."""
        key = self.gemini_api_key.strip()
        return bool(key) and not key.startswith("your_")

    @property
    def webhook_configured(self) -> bool:
        """Return True when an outgoing webhook URL is configured."""
        url = self.discord_webhook_url.strip()
        return bool(url) and url.startswith(("http://", "https://"))

    @property
    def resend_enabled(self) -> bool:
        """Return True when a Resend API key is configured for real email dispatch."""
        key = self.resend_api_key.strip()
        return bool(key) and not key.startswith("your_")

    @property
    def use_postgres(self) -> bool:
        """Return True when a PostgreSQL DATABASE_URL is configured."""
        url = self.database_url.strip().lower()
        return url.startswith(("postgres://", "postgresql://"))


def get_settings() -> Settings:
    """Build settings dynamically from the current process environment."""
    raw_db = os.getenv("DATABASE_PATH", str(BASE_DIR / "leads.db")).strip()
    db_path = raw_db if Path(raw_db).is_absolute() else str(BASE_DIR / raw_db)
    raw_origins = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite",
        discord_webhook_url=os.getenv("DISCORD_WEBHOOK_URL", "").strip(),
        resend_api_key=os.getenv("RESEND_API_KEY", "").strip(),
        resend_from_email=(
            os.getenv("RESEND_FROM_EMAIL", "AI Ops Automation <onboarding@resend.dev>").strip()
            or "AI Ops Automation <onboarding@resend.dev>"
        ),
        webhook_secret=os.getenv("WEBHOOK_SECRET", "").strip(),
        public_form_url=os.getenv("PUBLIC_FORM_URL", "").strip(),
        database_url=os.getenv("DATABASE_URL", "").strip(),
        database_path=db_path,
        cors_origins=origins,
    )
