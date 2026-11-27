import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus, urlparse, urlunparse

from dotenv import load_dotenv

_JIRA_AUTOMATION_ROOT = Path(__file__).resolve().parents[1]
_MONOREPO_ROOT = _JIRA_AUTOMATION_ROOT.parents[2]
_env_loaded = False

load_dotenv(_JIRA_AUTOMATION_ROOT / ".env")
if not os.environ.get("DATABASE_URL", "").strip():
    load_dotenv(_MONOREPO_ROOT / ".env")


def load_app_env() -> None:
    """Load monorepo and backend .env for monthly_report / SQLAlchemy helpers."""
    global _env_loaded
    if _env_loaded:
        return
    load_dotenv(_MONOREPO_ROOT / ".env")
    load_dotenv(_JIRA_AUTOMATION_ROOT / ".env", override=False)
    _env_loaded = True


def normalize_database_url(url: str) -> str:
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://") :]
    return url


def resolve_database_url() -> str:
    """SQLAlchemy URL from DATABASE_URL and/or POSTGRES_* (used by monthly_report)."""
    load_app_env()
    user = os.getenv("POSTGRES_USER", "postgres").strip()
    password = os.getenv("POSTGRES_PASSWORD", "postgres").strip()
    host = os.getenv("POSTGRES_HOST", "localhost").strip()
    port = os.getenv("POSTGRES_PORT", "5432").strip()
    database = os.getenv("POSTGRES_DB", "dsr_wsr_db").strip()

    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        safe_password = quote_plus(password) if password else ""
        auth = f"{quote_plus(user)}:{safe_password}" if safe_password else quote_plus(user)
        return normalize_database_url(f"postgresql://{auth}@{host}:{port}/{database}")

    parsed = urlparse(url)
    scheme = parsed.scheme.replace("+psycopg2", "").replace("+psycopg", "")
    if scheme not in ("postgresql", "postgres"):
        return normalize_database_url(url)

    if not parsed.password and password:
        hostname = parsed.hostname or host
        netloc_host = hostname
        parsed_port = parsed.port or (int(port) if port.isdigit() else None)
        if parsed_port:
            netloc_host = f"{netloc_host}:{parsed_port}"
        username = parsed.username or user
        netloc = f"{quote_plus(username)}:{quote_plus(password)}@{netloc_host}"
        path = parsed.path or f"/{database}"
        url = urlunparse(
            ("postgresql", netloc, path, parsed.params, parsed.query, parsed.fragment)
        )

    return normalize_database_url(url)


class Settings:
    """Application settings loaded from environment variables."""

    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql://postgres:postgres@localhost:5432/dsr_wsr_db",
    )

    postgres_user: str = os.getenv("POSTGRES_USER", "postgres")
    postgres_password: str = os.getenv("POSTGRES_PASSWORD", "postgres")
    postgres_host: str = os.getenv("POSTGRES_HOST", "localhost")
    postgres_port: str = os.getenv("POSTGRES_PORT", "5432")
    postgres_db: str = os.getenv("POSTGRES_DB", "dsr_wsr_db")

    # Google AI Studio Gemini (primary when GEMINI_API_KEY is set)
    gemini_api_key: str = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    gemini_vision_model: str = os.getenv(
        "GEMINI_VISION_MODEL", "gemini-3.5-flash-lite"
    )
    llm_provider: str = os.getenv("LLM_PROVIDER", "auto")
    wsr_llm_max_calls_per_minute: int = int(
        os.getenv("WSR_LLM_MAX_CALLS_PER_MINUTE", "10")
    )

    # Standard OpenAI (optional fallback)
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_vision_model: str = os.getenv("OPENAI_VISION_MODEL", "")

    # Azure OpenAI (optional fallback)
    azure_openai_endpoint: str = os.getenv("AZURE_OPENAI_ENDPOINT", "")
    azure_openai_api_key: str = os.getenv("AZURE_OPENAI_API_KEY", "")
    azure_openai_api_version: str = os.getenv(
        "AZURE_OPENAI_API_VERSION", "2024-02-15-preview"
    )
    azure_openai_model: str = os.getenv("AZURE_OPENAI_MODEL", "gpt-4o-mini")
    azure_openai_vision_model: str = os.getenv("AZURE_OPENAI_VISION_MODEL", "")

    # Microsoft Entra app — shared by OneDrive (delegated) and SharePoint (app-only)
    azure_client_id: str = os.getenv("AZURE_CLIENT_ID", "")
    azure_tenant_id: str = os.getenv("AZURE_TENANT_ID", "")
    azure_authority: str = os.getenv("AZURE_AUTHORITY", "")
    # Client secret — used for app-only / unattended SharePoint uploads
    azure_client_secret: str = os.getenv("AZURE_CLIENT_SECRET", "")
    azure_client_secret_id: str = os.getenv("AZURE_CLIENT_SECRET_ID", "")

    # Personal OneDrive upload (delegated device-code MSAL)
    onedrive_upload_folder: str = os.getenv("ONEDRIVE_UPLOAD_FOLDER", "WSR")
    onedrive_upload_enabled: bool = os.getenv(
        "ONEDRIVE_UPLOAD_ENABLED", ""
    ).lower() in ("1", "true", "yes")

    # SharePoint shared library (app-only client-secret MSAL — unattended)
    sharepoint_upload_enabled: bool = os.getenv(
        "SHAREPOINT_UPLOAD_ENABLED", ""
    ).lower() in ("1", "true", "yes")
    sharepoint_site_id: str = os.getenv("SHAREPOINT_SITE_ID", "")
    # Document library root for per-account folders (Shared Documents/<Account>/…)
    sharepoint_account_root: str = os.getenv(
        "SHAREPOINT_ACCOUNT_ROOT", "Shared Documents"
    )
    sharepoint_upload_folder: str = os.getenv(
        "SHAREPOINT_UPLOAD_FOLDER", "Shared Documents/WSR"
    )
    # Optional: explicit drive ID — blank → use site's default document library
    sharepoint_drive_id: str = os.getenv("SHAREPOINT_DRIVE_ID", "")
    # WSR template library (uploaded .pptx templates + their .json metadata live here)
    sharepoint_template_folder: str = os.getenv(
        "SHAREPOINT_TEMPLATE_FOLDER", "Shared Documents/WSR Template"
    )
    sharepoint_cadence_template_folder: str = os.getenv(
        "SHAREPOINT_CADENCE_TEMPLATE_FOLDER", "Shared Documents/Cadence Template"
    )
    sharepoint_cadence_folder: str = os.getenv(
        "SHAREPOINT_CADENCE_FOLDER", "Shared Documents/Cadence"
    )
    sharepoint_cadence_data_folder: str = os.getenv("SHAREPOINT_CADENCE_DATA_FOLDER", "")
    # Sidecar files for each deck (content JSON, preview text, manifest, validation
    # report + annotated images). Blank -> "<SHAREPOINT_UPLOAD_FOLDER>/_data".
    sharepoint_data_folder: str = os.getenv("SHAREPOINT_DATA_FOLDER", "")
    # Local scratch directory (disposable cache; SharePoint is the only durable store).
    # Blank -> <system temp>/dsr-wsr-work. Must be OUTSIDE the repository.
    wsr_work_dir: str = os.getenv("WSR_WORK_DIR", "")
    # Cached files in the work dir older than this are deleted at startup.
    wsr_cache_max_age_hours: float = float(os.getenv("WSR_CACHE_MAX_AGE_HOURS", "24"))

    # Cloud upload provider: google_drive | onedrive | sharepoint | (empty = use *_UPLOAD_ENABLED flags)
    cloud_upload_provider: str = os.getenv("CLOUD_UPLOAD_PROVIDER", "")

    # Google Drive upload via Drive API v3 (OAuth desktop client)
    google_drive_upload_folder: str = os.getenv("GOOGLE_DRIVE_UPLOAD_FOLDER", "WSR")
    google_drive_client_secret_file: str = os.getenv(
        "GOOGLE_DRIVE_CLIENT_SECRET_FILE", ""
    )
    google_drive_upload_enabled: bool = os.getenv(
        "GOOGLE_DRIVE_UPLOAD_ENABLED", ""
    ).lower() in ("1", "true", "yes")

    # Slide preview export: auto | com | remote | libreoffice
    ppt_render_backend: str = os.getenv("PPT_RENDER_BACKEND", "auto")
    libreoffice_path: str = os.getenv("LIBREOFFICE_PATH", "")
    pdftoppm_path: str = os.getenv("PDFTOPPM_PATH", "")
    ppt_render_remote_url: str = os.getenv("PPT_RENDER_REMOTE_URL", "")
    ppt_render_remote_token: str = os.getenv("PPT_RENDER_REMOTE_TOKEN", "")
    ppt_render_remote_timeout_sec: int = int(
        os.getenv("PPT_RENDER_REMOTE_TIMEOUT_SEC", "300")
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


def resolve_llm_provider(settings: Settings | None = None) -> str:
    """Return active LLM provider: gemini, azure, openai, or none."""
    s = settings or get_settings()
    preference = (s.llm_provider or "auto").lower()

    has_gemini = bool(s.gemini_api_key)
    has_azure = bool(s.azure_openai_endpoint and s.azure_openai_api_key)
    has_openai = bool(s.openai_api_key)

    if preference == "gemini":
        return "gemini" if has_gemini else "none"
    if preference == "azure":
        return "azure" if has_azure else "none"
    if preference == "openai":
        return "openai" if has_openai else "none"

    # auto: prefer Gemini, then Azure, then OpenAI
    if has_gemini:
        return "gemini"
    if has_azure:
        return "azure"
    if has_openai:
        return "openai"
    return "none"


def llm_configured(settings: Settings | None = None) -> bool:
    """True when any supported LLM provider is configured."""
    return resolve_llm_provider(settings) != "none"
