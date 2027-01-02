import os
import secrets
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_dir(env_val: str | None, default_name: str) -> Path:
    p = Path(env_val) if env_val else BASE_DIR / default_name
    if not p.is_absolute():
        p = BASE_DIR / p
    p.mkdir(parents=True, exist_ok=True)
    return p


class BaseConfig:
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)
    FLASK_ENV = os.getenv("FLASK_ENV", "production")
    DEBUG = False
    TESTING = False

    # Database
    _raw_db = os.getenv("DATABASE_URL", "sqlite:///instance/tracedf.db")
    if _raw_db.startswith("sqlite:///") and not _raw_db.startswith("sqlite:////"):
        rel = _raw_db[len("sqlite:///"):]
        db_path = BASE_DIR / rel
        db_path.parent.mkdir(parents=True, exist_ok=True)
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path.as_posix()}"
    else:
        SQLALCHEMY_DATABASE_URI = _raw_db

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
    }

    # Sessions & Cookies
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _as_bool(os.getenv("SESSION_COOKIE_SECURE"), False)
    SESSION_LIFETIME_MINUTES = int(os.getenv("SESSION_LIFETIME_MINUTES", "60"))
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=SESSION_LIFETIME_MINUTES)

    # CORS
    CORS_ORIGINS = [
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
        if o.strip()
    ]

    # Security
    FORCE_HTTPS = _as_bool(os.getenv("FORCE_HTTPS"), False)
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    LOGIN_RATE_LIMIT = os.getenv("LOGIN_RATE_LIMIT", "5 per minute")
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_SIZE_MB", "200")) * 1024 * 1024

    # Storage & Encryption
    DATA_ENCRYPTION_KEY = os.getenv("DATA_ENCRYPTION_KEY", "")
    STORAGE_ROOT = _resolve_dir(os.getenv("STORAGE_ROOT"), "storage")
    QUARANTINE_ROOT = _resolve_dir(os.getenv("QUARANTINE_ROOT"), "quarantine")
    BACKUP_ROOT = _resolve_dir(os.getenv("BACKUP_ROOT"), "backups")
    BACKUP_RETENTION_DAYS = int(os.getenv("BACKUP_RETENTION_DAYS", "30"))

    # AI / LLM
    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "none").strip().lower()
    LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
    LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini").strip()
    LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    ALLOW_EXTERNAL_AI_TRANSMISSION = _as_bool(os.getenv("ALLOW_EXTERNAL_AI_TRANSMISSION"), False)

    # Embeddings
    EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "local").strip().lower()
    EMBEDDING_API_KEY = os.getenv("EMBEDDING_API_KEY", "").strip()
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small").strip()

    # Speech-to-Text
    STT_PROVIDER = os.getenv("STT_PROVIDER", "none").strip().lower()
    STT_API_KEY = os.getenv("STT_API_KEY", "").strip()
    STT_MODEL = os.getenv("STT_MODEL", "whisper-1").strip()

    # Historical Search APIs
    SERPAPI_KEY = os.getenv("SERPAPI_KEY", "").strip()
    TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "").strip()
    NEWSAPI_KEY = os.getenv("NEWSAPI_KEY", "").strip()

    # Allowed upload extensions
    ALLOWED_EXTENSIONS = {
        "jpg", "jpeg", "png", "gif", "webp", "tif", "tiff", "bmp", "heic",
        "mp4", "mov", "avi", "mkv", "webm", "wmv", "m4v",
        "mp3", "wav", "flac", "ogg", "m4a", "aac", "wma",
        "pdf", "txt", "csv", "json", "xml", "log", "md", "rtf", "html", "htm", "eml",
        "doc", "docx", "xls", "xlsx", "ppt", "pptx", "zip",
    }


class DevelopmentConfig(BaseConfig):
    DEBUG = False  # Keep debug console disabled for security even in dev


class ProductionConfig(BaseConfig):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    FORCE_HTTPS = True
    if not os.getenv("SECRET_KEY") or os.getenv("SECRET_KEY") == "replace-with-a-long-random-secret-key":
        pass  # Validated on startup in production


def get_config():
    env = os.getenv("FLASK_ENV", "development").strip().lower()
    if env == "production":
        return ProductionConfig
    return DevelopmentConfig
