"""Application configuration loaded from environment variables.

``create_app()`` instantiates the appropriate config class and passes it to
``app.config.from_object()``.  Secrets are **never** hard-coded — only
development-friendly fallbacks exist for local dev convenience.
"""
from __future__ import annotations

import datetime
import logging
import os
import sys

from dotenv import load_dotenv

load_dotenv()

log = logging.getLogger("tutortrack.config")

# The one setting for which Gemini model the app uses (audit point 17).
# Change it in the server's .env (GEMINI_MODEL=...) without a code change.
GEMINI_MODEL: str = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"


def _asset_version() -> str:
    """Version tag added to CSS/JS links (``?v=...``).

    nginx caches /static/ for 30 days, so the tag must change whenever the
    files change. It is a short hash of the files themselves, so every deploy
    that changes them refreshes browsers on its own. An ASSET_VERSION env
    value, if set, is kept as a prefix for manual bumps.
    """
    import hashlib

    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
    digest = hashlib.sha1()
    for rel in ("css/main.css", "js/landing.js", "js/win_effects.js"):
        try:
            with open(os.path.join(root, rel), "rb") as fh:
                digest.update(fh.read())
        except OSError:
            continue
    content = digest.hexdigest()[:10]
    manual = os.environ.get("ASSET_VERSION", "").strip()
    return f"{manual}-{content}" if manual else content

# ---------------------------------------------------------------------------
# Production startup guard
# ---------------------------------------------------------------------------
_REQUIRED_PROD_ENV = (
    "FLASK_SECRET_KEY",
    "DATABASE_URL",
)
_RECOMMENDED_PROD_ENV = (
    "GEMINI_API_KEY",
    "SUPABASE_URL",
    "SUPABASE_SERVICE_KEY",
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "MAIL_USERNAME",
    "MAIL_PASSWORD",
    "RAZORPAY_KEY_ID",
    "RAZORPAY_KEY_SECRET",
)


def _validate_env() -> None:
    """Crash loudly when required vars are missing in production."""
    is_prod = os.environ.get("FLASK_ENV") == "production" or os.environ.get("RENDER")
    is_pr = os.environ.get("IS_PULL_REQUEST")

    if is_prod and not is_pr:
        missing = [k for k in _REQUIRED_PROD_ENV if not os.environ.get(k)]
        if missing:
            log.critical(
                "FATAL: required env vars missing in production: %s. "
                "Refusing to start (IS_PULL_REQUEST not detected).",
                ", ".join(missing),
            )
            sys.exit(1)
    elif is_pr:
        log.info(
            "Pull Request Preview detected. Skipping fatal env checks "
            "and falling back to defaults."
        )
        soft_missing = [k for k in _RECOMMENDED_PROD_ENV if not os.environ.get(k)]
        if soft_missing:
            log.warning(
                "Missing recommended env vars (feature will be disabled): %s",
                ", ".join(soft_missing),
            )


def _mail_sender() -> str:
    """The "from" address. The mail login is only used when it is an address
    itself: some providers have a fixed login name (Resend: "resend")."""
    login = os.environ.get("MAIL_USERNAME", "")
    return (
        os.environ.get("MAIL_DEFAULT_SENDER")
        or (login if "@" in login else "")
        or "support@thetutortrack.com"
    )


def _resolve_db_uri() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if url:
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        return url.strip()
    return "sqlite:///tutortrack.db"


def _resolve_limiter_storage_uri() -> str:
    # Both names have been used in this codebase; either works (plan B6).
    explicit = os.environ.get("LIMITER_STORAGE_URI") or os.environ.get("RATELIMIT_STORAGE_URI")
    if explicit:
        return explicit
    redis_url = os.environ.get("REDIS_URL")
    if redis_url:
        return redis_url
    if _is_production():
        log.warning(
            "LIMITER_STORAGE_URI and REDIS_URL unset in production — "
            "rate limiter using in-memory backend. "
            "Limits will NOT be shared across workers. "
            "Set REDIS_URL for proper multi-worker rate limiting."
        )
    return "memory://"


def _is_production() -> bool:
    """The one test for "this is the live server" (plan B7).

    The app used to have three different versions of this check; the Lightsail
    server sets HETZNER/IS_PRODUCTION, which only some of them looked at, so
    the weak-secret check and strict CSRF were off there.
    """
    return (
        os.environ.get("FLASK_ENV") == "production"
        or bool(os.environ.get("RENDER"))
        or bool(os.environ.get("IS_PRODUCTION"))
        or bool(os.environ.get("HETZNER"))
    )


def is_production() -> bool:
    """Public name for _is_production()."""
    return _is_production()


class Config:
    """Default configuration — development-safe, production-strict."""

    IS_PRODUCTION: bool = _is_production()

    # --- Core Flask ---
    SECRET_KEY: str = os.environ.get("FLASK_SECRET_KEY") or (
        "dev-only-local-secret-key" if not _is_production() else None  # type: ignore[assignment]
    )
    ASSET_VERSION: str = _asset_version()

    @classmethod
    def validate(cls) -> None:
        """Fail fast on unsafe production config. Called from create_app().

        (Was a dead ``__post_init__`` — Config is not a dataclass, so it
        never ran.)
        """
        if cls.IS_PRODUCTION and (
            not cls.SECRET_KEY or cls.SECRET_KEY == "dev-only-local-secret-key"
        ):
            raise RuntimeError(
                "FLASK_SECRET_KEY must be set to a strong random value in production. "
                "Generate one with: python -c \"import secrets; print(secrets.token_hex(32))\""
            )
    TESTING: bool = os.environ.get("APP_ENV") == "testing"

    # --- CSRF / Session ---
    WTF_CSRF_ENABLED: bool = os.environ.get("APP_ENV") != "testing"
    WTF_CSRF_SSL_STRICT: bool = IS_PRODUCTION
    SESSION_COOKIE_SECURE: bool = IS_PRODUCTION
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    PERMANENT_SESSION_LIFETIME: datetime.timedelta = datetime.timedelta(days=30)

    # --- Database ---
    SQLALCHEMY_DATABASE_URI: str = _resolve_db_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False

    # --- Upload ---
    MAX_CONTENT_LENGTH: int = 10 * 1024 * 1024  # 10 MB

    # --- Mail ---
    MAIL_SERVER: str = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT: int = int(os.environ.get("MAIL_PORT", "587"))
    MAIL_USE_TLS: bool = os.environ.get("MAIL_USE_TLS", "true").lower() in (
        "true",
        "1",
        "yes",
    )
    MAIL_USERNAME: str | None = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD: str | None = os.environ.get("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER: str = _mail_sender()
    SUPPORT_EMAIL: str = os.environ.get("SUPPORT_EMAIL") or "support@thetutortrack.com"

    # --- Rate Limiter ---
    RATELIMIT_STORAGE_URI: str = _resolve_limiter_storage_uri()
    RATELIMIT_STRATEGY: str = "fixed-window"
    RATELIMIT_ENABLED: bool = os.environ.get("APP_ENV") != "testing"

    # --- Gemini / AI ---
    GEMINI_API_KEY: str | None = os.environ.get("GEMINI_API_KEY") or os.environ.get(
        "GOOGLE_API_KEY"
    )
    GEMINI_PROMPT_MAX_CHARS: int = int(
        os.environ.get("GEMINI_PROMPT_MAX_CHARS", "20000")
    )

    # --- Supabase ---
    SUPABASE_URL: str | None = os.environ.get("SUPABASE_URL") or os.environ.get(
        "NEXT_PUBLIC_SUPABASE_URL"
    )
    SUPABASE_KEY: str | None = (
        os.environ.get("SUPABASE_SERVICE_KEY")
        or os.environ.get("SUPABASE_KEY")
        or os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY")
    )
    SUPABASE_HOMEWORK_BUCKET: str = os.environ.get(
        "SUPABASE_HOMEWORK_BUCKET", "homework-materials"
    )

    # --- OAuth ---
    GOOGLE_CLIENT_ID: str | None = os.environ.get("GOOGLE_CLIENT_ID")
    GOOGLE_CLIENT_SECRET: str | None = os.environ.get("GOOGLE_CLIENT_SECRET")

    # --- Token signing ---
    TOKEN_SIGNING_KEY: str = os.environ.get("TOKEN_SIGNING_KEY", SECRET_KEY)

    # --- Razorpay ---
    RAZORPAY_KEY_ID: str | None = os.environ.get("RAZORPAY_KEY_ID")
    RAZORPAY_KEY_SECRET: str | None = os.environ.get("RAZORPAY_KEY_SECRET")

    # --- SEO & Analytics ---
    GOOGLE_SITE_VERIFICATION: str | None = os.environ.get("GOOGLE_SITE_VERIFICATION")
    SOCIAL_SAME_AS: str | None = os.environ.get("SOCIAL_SAME_AS")
    POSTHOG_KEY: str | None = os.environ.get("POSTHOG_KEY")

    # --- Bot Protection (Cloudflare Turnstile) ---
    CF_TURNSTILE_SITE_KEY: str = os.environ.get("CF_TURNSTILE_SITE_KEY", "")
    CF_TURNSTILE_SECRET_KEY: str = os.environ.get("CF_TURNSTILE_SECRET_KEY", "")

    # --- Encryption ---
    DATA_ENCRYPTION_KEY: str | None = os.environ.get("DATA_ENCRYPTION_KEY")

    # --- Upload ---
    UPLOAD_FOLDER: str = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "instance", "uploads",
    )
    ALLOWED_UPLOAD_EXTENSIONS: frozenset[str] = frozenset({
        ".pdf", ".doc", ".docx", ".ppt", ".pptx",
        ".xls", ".xlsx", ".png", ".jpg", ".jpeg",
        ".gif", ".webp", ".txt", ".csv", ".zip",
    })
