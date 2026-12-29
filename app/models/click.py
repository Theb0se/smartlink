from datetime import datetime, timezone

from app import db


def utcnow_naive() -> datetime:
    """Return current UTC time as a naive datetime for consistent SQLite storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Click(db.Model):
    __tablename__ = "clicks"

    id = db.Column(db.Integer, primary_key=True)
    url_id = db.Column(
        db.Integer,
        db.ForeignKey("urls.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    clicked_at = db.Column(db.DateTime, nullable=False, default=utcnow_naive, index=True)
    browser = db.Column(db.String(100), nullable=False, default="Unknown", index=True)
    browser_version = db.Column(db.String(50), nullable=True)
    operating_system = db.Column(db.String(100), nullable=False, default="Unknown", index=True)
    device_type = db.Column(db.String(30), nullable=False, default="unknown", index=True)
    ip_address = db.Column(db.String(64), nullable=True)
    country = db.Column(db.String(100), nullable=True, index=True)
    region = db.Column(db.String(100), nullable=True)
    city = db.Column(db.String(100), nullable=True)
    referrer = db.Column(db.Text, nullable=True)

    url = db.relationship("URL", back_populates="clicks")

    @property
    def location_label(self) -> str:
        parts = [p for p in (self.city, self.region, self.country) if p]
        if parts:
            return ", ".join(parts)
        return "Unknown"

    def __repr__(self) -> str:
        return f"<Click url_id={self.url_id} at={self.clicked_at.isoformat()} device={self.device_type}>"
