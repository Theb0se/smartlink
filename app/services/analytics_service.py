from datetime import datetime, timedelta

from sqlalchemy import func
from user_agents import parse as parse_ua

from app import db
from app.models.click import Click
from app.models.url import URL, utcnow_naive


def parse_user_agent_info(ua_string: str | None) -> dict:
    """Parse browser, OS, and device category from a User-Agent string."""
    if not ua_string or not ua_string.strip():
        return {
            "browser": "Unknown",
            "browser_version": None,
            "operating_system": "Unknown",
            "device_type": "unknown",
        }

    try:
        ua = parse_ua(ua_string)
    except Exception:
        return {
            "browser": "Unknown",
            "browser_version": None,
            "operating_system": "Unknown",
            "device_type": "unknown",
        }

    browser_family = (ua.browser.family or "").strip()
    if not browser_family or browser_family.lower() == "other":
        browser_family = "Unknown"

    browser_version = (ua.browser.version_string or "").strip() or None
    if browser_version and len(browser_version) > 50:
        browser_version = browser_version[:50]

    os_family = (ua.os.family or "").strip()
    if not os_family or os_family.lower() == "other":
        os_family = "Unknown"

    if ua.is_tablet:
        device_type = "tablet"
    elif ua.is_mobile:
        device_type = "mobile"
    elif ua.is_pc:
        device_type = "desktop"
    else:
        device_type = "unknown"

    return {
        "browser": browser_family[:100],
        "browser_version": browser_version,
        "operating_system": os_family[:100],
        "device_type": device_type,
    }


def record_click(url_obj: URL, user_agent_string: str | None) -> Click:
    """Create and persist a Click record for a valid redirect event."""
    ua_info = parse_user_agent_info(user_agent_string)
    click = Click(
        url_id=url_obj.id,
        clicked_at=utcnow_naive(),
        browser=ua_info["browser"],
        browser_version=ua_info["browser_version"],
        operating_system=ua_info["operating_system"],
        device_type=ua_info["device_type"],
    )
    db.session.add(click)
    db.session.commit()
    return click


def _build_distribution(column, url_id: int | None = None, limit: int = 8) -> dict:
    """Return sorted label/count arrays for a Click metadata column."""
    query = db.session.query(column, func.count(Click.id))
    if url_id is not None:
        query = query.filter(Click.url_id == url_id)
    rows = query.group_by(column).order_by(func.count(Click.id).desc()).all()

    labels = []
    counts = []
    other_count = 0
    for idx, (label, count) in enumerate(rows):
        clean_label = (label or "Unknown").strip() or "Unknown"
        if idx < limit - 1 or len(rows) <= limit:
            labels.append(clean_label)
            counts.append(int(count))
        else:
            other_count += int(count)

    if other_count > 0:
        labels.append("Other")
        counts.append(other_count)

    return {"labels": labels, "counts": counts}


def _build_clicks_over_time(days: int = 14, url_id: int | None = None) -> dict:
    """Build daily click counts covering the last `days` days (including zero days)."""
    today = utcnow_naive().date()
    start_date = today - timedelta(days=days - 1)
    start_dt = datetime.combine(start_date, datetime.min.time())

    query = db.session.query(func.date(Click.clicked_at), func.count(Click.id)).filter(
        Click.clicked_at >= start_dt
    )
    if url_id is not None:
        query = query.filter(Click.url_id == url_id)
    rows = query.group_by(func.date(Click.clicked_at)).all()
    counts_by_day = {str(day_str): int(cnt) for day_str, cnt in rows}

    labels = []
    counts = []
    for i in range(days):
        d = start_date + timedelta(days=i)
        iso = d.isoformat()
        labels.append(d.strftime("%b %d"))
        counts.append(counts_by_day.get(iso, 0))

    return {"labels": labels, "counts": counts}


def get_top_links(limit: int = 5) -> list[dict]:
    """Return top-performing URLs ordered by actual click count descending."""
    rows = (
        db.session.query(URL, func.count(Click.id).label("click_count"))
        .outerjoin(Click, URL.id == Click.url_id)
        .group_by(URL.id)
        .order_by(func.count(Click.id).desc(), URL.created_at.desc())
        .limit(limit)
        .all()
    )
    return [{"url": url, "click_count": int(cnt)} for url, cnt in rows]


def get_recent_links(limit: int = 5) -> list[dict]:
    """Return most recently created URLs along with their click counts."""
    rows = (
        db.session.query(URL, func.count(Click.id).label("click_count"))
        .outerjoin(Click, URL.id == Click.url_id)
        .group_by(URL.id)
        .order_by(URL.created_at.desc())
        .limit(limit)
        .all()
    )
    return [{"url": url, "click_count": int(cnt)} for url, cnt in rows]


def get_dashboard_stats(days: int = 14) -> dict:
    """Compute real-time dashboard KPIs, tables, and chart series from SQLite."""
    now = utcnow_naive()
    total_urls = db.session.query(func.count(URL.id)).scalar() or 0
    total_clicks = db.session.query(func.count(Click.id)).scalar() or 0
    active_links = (
        db.session.query(func.count(URL.id))
        .filter(
            URL.is_active.is_(True),
            db.or_(URL.expires_at.is_(None), URL.expires_at > now),
        )
        .scalar()
        or 0
    )
    avg_clicks = round(total_clicks / total_urls, 1) if total_urls > 0 else 0.0

    # Format device labels for display (Desktop, Mobile, Tablet, Unknown)
    device_raw = _build_distribution(Click.device_type)
    device_dist = {
        "labels": [lbl.title() for lbl in device_raw["labels"]],
        "counts": device_raw["counts"],
    }

    return {
        "total_urls": int(total_urls),
        "total_clicks": int(total_clicks),
        "active_links": int(active_links),
        "inactive_links": int(total_urls - active_links),
        "avg_clicks": avg_clicks,
        "recent_links": get_recent_links(limit=5),
        "top_links": get_top_links(limit=5),
        "activity_chart": _build_clicks_over_time(days=days),
        "browser_chart": _build_distribution(Click.browser),
        "os_chart": _build_distribution(Click.operating_system),
        "device_chart": device_dist,
    }


def get_global_analytics(days: int = 30) -> dict:
    """Compute full aggregate analytics across all links."""
    stats = get_dashboard_stats(days=days)
    recent_clicks = (
        Click.query.order_by(Click.clicked_at.desc()).limit(25).all()
    )
    stats["top_links"] = get_top_links(limit=10)
    stats["recent_clicks"] = recent_clicks
    stats["days"] = days
    return stats


def get_link_analytics(url_id: int, days: int = 30) -> dict:
    """Compute detailed analytics for a single URL."""
    total_clicks = Click.query.filter_by(url_id=url_id).count()
    device_raw = _build_distribution(Click.device_type, url_id=url_id)
    device_dist = {
        "labels": [lbl.title() for lbl in device_raw["labels"]],
        "counts": device_raw["counts"],
    }

    recent_clicks = (
        Click.query.filter_by(url_id=url_id)
        .order_by(Click.clicked_at.desc())
        .limit(50)
        .all()
    )

    return {
        "total_clicks": int(total_clicks),
        "activity_chart": _build_clicks_over_time(days=days, url_id=url_id),
        "browser_chart": _build_distribution(Click.browser, url_id=url_id),
        "os_chart": _build_distribution(Click.operating_system, url_id=url_id),
        "device_chart": device_dist,
        "recent_clicks": recent_clicks,
        "days": days,
    }
