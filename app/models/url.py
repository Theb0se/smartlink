from datetime import datetime, timezone

from app import db


def utcnow_naive() -> datetime:
    """Return current UTC time as a naive datetime for consistent SQLite storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class URL(db.Model):
    __tablename__ = "urls"

    id = db.Column(db.Integer, primary_key=True)
    original_url = db.Column(db.Text, nullable=False)
    short_code = db.Column(db.String(32), unique=True, index=True, nullable=False)
    title = db.Column(db.String(200), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow_naive, index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    expires_at = db.Column(db.DateTime, nullable=True, index=True)

    clicks = db.relationship(
        "Click",
        back_populates="url",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="dynamic",
    )

    @property
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return self.expires_at <= utcnow_naive()

    @property
    def is_effectively_active(self) -> bool:
        return bool(self.is_active) and not self.is_expired

    @property
    def status_label(self) -> str:
        if self.is_expired:
            return "expired"
        return "active" if self.is_active else "inactive"

    @property
    def display_title(self) -> str:
        if self.title and self.title.strip():
            return self.title.strip()
        return self.original_url

    @property
    def click_count(self) -> int:
        return self.clicks.count()

    def __repr__(self) -> str:
        return f"<URL {self.short_code} -> {self.original_url[:40]}>"
