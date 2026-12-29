import json
import re
import secrets
import string
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from flask import current_app, request
from sqlalchemy.exc import IntegrityError

from app import db
from app.models.url import URL, utcnow_naive

ALPHABET = string.ascii_letters + string.digits
CUSTOM_CODE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,32}$")
SETTINGS_FILENAME = "settings.json"


class URLValidationError(ValueError):
    """Raised when a submitted URL, custom code, or expiration is invalid."""


def _settings_path() -> Path:
    instance_dir = Path(current_app.instance_path)
    instance_dir.mkdir(parents=True, exist_ok=True)
    return instance_dir / SETTINGS_FILENAME


def load_settings() -> dict:
    """Load local application settings stored in instance/settings.json."""
    defaults = {
        "base_url": current_app.config.get("DEFAULT_BASE_URL", ""),
        "default_code_length": current_app.config.get("SHORT_CODE_LENGTH", 6),
        "default_expiry_days": 0,
    }
    path = _settings_path()
    if not path.exists():
        return defaults
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            defaults.update({k: v for k, v in data.items() if k in defaults})
    except (OSError, ValueError):
        pass
    return defaults


def save_settings(base_url: str, default_code_length: int, default_expiry_days: int) -> dict:
    """Validate and persist local application settings."""
    cleaned_base = (base_url or "").strip().rstrip("/")
    if cleaned_base:
        parsed = urlparse(cleaned_base)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise URLValidationError(
                "Base URL must start with http:// or https:// and include a valid host (e.g. http://192.168.1.5:5000)."
            )

    try:
        code_len = int(default_code_length)
    except (TypeError, ValueError) as exc:
        raise URLValidationError("Default short code length must be a number.") from exc
    if not (4 <= code_len <= 12):
        raise URLValidationError("Default short code length must be between 4 and 12 characters.")

    try:
        exp_days = int(default_expiry_days)
    except (TypeError, ValueError) as exc:
        raise URLValidationError("Default expiry days must be a number.") from exc
    if not (0 <= exp_days <= 3650):
        raise URLValidationError("Default expiry days must be between 0 (never) and 3650.")

    payload = {
        "base_url": cleaned_base,
        "default_code_length": code_len,
        "default_expiry_days": exp_days,
    }
    _settings_path().write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def build_short_url(short_code: str, base_url_override: str | None = None) -> str:
    """Construct the full reachable short URL for display and QR generation."""
    if base_url_override:
        base = base_url_override.rstrip("/")
    else:
        settings = load_settings()
        configured = (settings.get("base_url") or "").strip().rstrip("/")
        if configured:
            base = configured
        else:
            try:
                base = request.host_url.rstrip("/")
            except RuntimeError:
                base = "http://127.0.0.1:5000"
    return f"{base}/{short_code}"


def validate_and_normalize_url(raw_url: str) -> str:
    """Validate that raw_url is a well-formed HTTP or HTTPS URL."""
    if not raw_url or not isinstance(raw_url, str):
        raise URLValidationError("Please enter a destination URL.")

    url = raw_url.strip()
    if not url:
        raise URLValidationError("Please enter a destination URL.")

    if len(url) > current_app.config.get("MAX_URL_LENGTH", 2048):
        raise URLValidationError("The URL is too long (maximum 2048 characters).")

    if any(ch.isspace() or ord(ch) < 32 for ch in url):
        raise URLValidationError("The URL contains invalid whitespace or control characters.")

    parsed = urlparse(url)
    if parsed.scheme.lower() not in ("http", "https"):
        raise URLValidationError("Only http:// and https:// URLs are allowed.")

    if not parsed.netloc or not parsed.hostname:
        raise URLValidationError("Please enter a valid URL including a domain name (e.g. https://example.com).")

    hostname = parsed.hostname
    # Require a dot in hostname unless localhost or IPv6 literal
    if hostname != "localhost" and ":" not in hostname and "." not in hostname:
        raise URLValidationError("Please enter a valid domain name (e.g. https://example.com).")

    # Normalize scheme to lowercase
    normalized = parsed._replace(scheme=parsed.scheme.lower()).geturl()
    return normalized


def validate_custom_code(raw_code: str) -> str:
    """Validate an optional user-provided short code."""
    code = (raw_code or "").strip()
    if not CUSTOM_CODE_PATTERN.match(code):
        raise URLValidationError(
            "Custom code must be 3–32 characters using only letters, numbers, hyphens, or underscores."
        )
    if code.lower() in current_app.config.get("RESERVED_SLUGS", frozenset()):
        raise URLValidationError(f"'{code}' is a reserved path name. Please choose another short code.")
    if URL.query.filter_by(short_code=code).first() is not None:
        raise URLValidationError(f"The short code '{code}' is already in use. Please choose another one.")
    return code


def parse_expiration(raw_value: str | None) -> datetime | None:
    """Parse an HTML datetime-local string into a naive datetime and verify it is in the future."""
    if not raw_value:
        return None
    text = raw_value.strip()
    if not text:
        return None

    parsed = None
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(text, fmt)
            break
        except ValueError:
            continue

    if parsed is None:
        raise URLValidationError("Invalid expiration date format.")

    if parsed <= utcnow_naive():
        raise URLValidationError("Expiration date must be in the future (UTC).")

    return parsed


def generate_unique_short_code(length: int | None = None, max_retries: int | None = None) -> str:
    """Generate a cryptographically random unique Base62 short code."""
    settings = load_settings()
    code_length = length or int(settings.get("default_code_length", 6))
    retries = max_retries or int(current_app.config.get("MAX_SHORT_CODE_RETRIES", 15))
    reserved = current_app.config.get("RESERVED_SLUGS", frozenset())

    for attempt in range(retries):
        current_len = code_length + (1 if attempt >= retries // 2 else 0)
        candidate = "".join(secrets.choice(ALPHABET) for _ in range(current_len))
        if candidate.lower() in reserved:
            continue
        if URL.query.filter_by(short_code=candidate).first() is None:
            return candidate

    raise RuntimeError("Unable to generate a unique short code after multiple attempts.")


def create_short_url(
    original_url: str,
    title: str | None = None,
    custom_code: str | None = None,
    expires_at: datetime | None = None,
) -> URL:
    """Validate inputs, generate a unique short code, and persist the URL record."""
    normalized_url = validate_and_normalize_url(original_url)
    cleaned_title = (title or "").strip()[:200] or None

    if custom_code and custom_code.strip():
        code = validate_custom_code(custom_code)
        new_url = URL(
            original_url=normalized_url,
            short_code=code,
            title=cleaned_title,
            is_active=True,
            expires_at=expires_at,
        )
        db.session.add(new_url)
        try:
            db.session.commit()
            return new_url
        except IntegrityError as exc:
            db.session.rollback()
            raise URLValidationError(f"The short code '{code}' is already in use.") from exc

    # Random code with IntegrityError retry protection for concurrent inserts
    max_attempts = 5
    for _ in range(max_attempts):
        code = generate_unique_short_code()
        new_url = URL(
            original_url=normalized_url,
            short_code=code,
            title=cleaned_title,
            is_active=True,
            expires_at=expires_at,
        )
        db.session.add(new_url)
        try:
            db.session.commit()
            return new_url
        except IntegrityError:
            db.session.rollback()
            continue

    raise RuntimeError("Failed to persist a unique short code due to repeated collisions.")
