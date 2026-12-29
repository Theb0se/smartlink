import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"


def _load_or_create_secret_key() -> str:
    """Return a secret key from env, or persist a random one inside instance/."""
    env_key = os.environ.get("SMARTLINK_SECRET_KEY") or os.environ.get("SECRET_KEY")
    if env_key:
        return env_key

    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    secret_file = INSTANCE_DIR / ".secret_key"
    if secret_file.exists():
        stored = secret_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored

    generated = secrets.token_urlsafe(32)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


class Config:
    APP_NAME = "SmartLink"
    APP_SUBTITLE = "URL Shortener & Link Analytics System"
    APP_VERSION = "1.0.0"

    SECRET_KEY = _load_or_create_secret_key()
    INSTANCE_DIR = INSTANCE_DIR

    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{INSTANCE_DIR / 'smartlink.db'}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SHORT_CODE_LENGTH = int(os.environ.get("SMARTLINK_CODE_LENGTH", 6))
    MAX_SHORT_CODE_RETRIES = 15
    DEFAULT_BASE_URL = os.environ.get("SMARTLINK_BASE_URL", "").strip().rstrip("/")
    LINKS_PER_PAGE = 10
    MAX_URL_LENGTH = 2048

    # Session & CSRF cookie hardening for local usage
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    RESERVED_SLUGS = frozenset(
        {
            "links",
            "analytics",
            "settings",
            "about",
            "api",
            "static",
            "qr",
            "health",
            "favicon.ico",
            "robots.txt",
            "admin",
            "dashboard",
            "create",
            "new",
        }
    )


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "smartlink-test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
