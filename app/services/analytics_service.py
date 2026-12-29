import ipaddress
import json
from datetime import datetime, timedelta
from urllib.error import URLError
from urllib.request import urlopen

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


def get_client_ip(req) -> str | None:
    """Extract visitor IP address, respecting X-Forwarded-For behind proxies."""
    forwarded = req.headers.get("X-Forwarded-For", "").strip()
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first[:64]
    remote = (req.remote_addr or "").strip()
    return remote[:64] if remote else None


def is_private_or_local_ip(ip_str: str | None) -> bool:
    """Return True for loopback, private LAN, or invalid IP addresses."""
    if not ip_str:
        return True
    try:
        ip_obj = ipaddress.ip_address(ip_str.strip())
        return bool(ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_reserved or ip_obj.is_link_local)
    except ValueError:
        return True


def lookup_ip_geolocation(ip_str: str | None, timeout: float = 2.0) -> dict:
    """Resolve approximate country/region/city for a public IP via ip-api.com (best-effort)."""
    if not ip_str:
        return {"country": "Unknown", "region": None, "city": None}

    if is_private_or_local_ip(ip_str):
        return {"country": "Local Network", "region": None, "city": "LAN / Localhost"}

    api_url = f"http://ip-api.com/json/{ip_str}?fields=status,country,regionName,city"
    try:
        with urlopen(api_url, timeout=timeout) as resp:
            if resp.status != 200:
                return {"country": "Unknown", "region": None, "city": None}
            payload = json.loads(resp.read().decode("utf-8"))
            if payload.get("status") != "success":
                return {"country": "Unknown", "region": None, "city": None}
            country = (payload.get("country") or "").strip()[:100] or "Unknown"
            region = (payload.get("regionName") or "").strip()[:100] or None
            city = (payload.get("city") or "").strip()[:100] or None
            return {"country": country, "region": region, "city": city}
    except (URLError, OSError, ValueError, TimeoutError):
        return {"country": "Unknown", "region": None, "city": None}


def record_click(url_obj: URL, user_agent_string: str | None, ip_address: str | None = None) -> Click:
    """Create and persist a Click record with device and IP geolocation metadata."""
    ua_info = parse_user_agent_info(user_agent_string)
    cleaned_ip = (ip_address or "").strip()[:64] or None
    geo = lookup_ip_geolocation(cleaned_ip)
    click = Click(
        url_id=url_obj.id,
        clicked_at=utcnow_naive(),
        browser=ua_info["browser"],
        browser_version=ua_info["browser_version"],
        operating_system=ua_info["operating_system"],
        device_type=ua_info["device_type"],
        ip_address=cleaned_ip,
        country=geo["country"],
        region=geo["region"],
        city=geo["city"],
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


def get_location_breakdown(url_id: int | None = None, limit: int = 8) -> list[dict]:
    """Return top countries/regions sorted by click count with percentages."""
    query = db.session.query(Click.country, func.count(Click.id))
    if url_id is not None:
        query = query.filter(Click.url_id == url_id)
    rows = query.group_by(Click.country).order_by(func.count(Click.id).desc()).all()
    total = sum(int(cnt) for _, cnt in rows)
    if total == 0:
        return []
    result = []
    for country, count in rows[:limit]:
        label = (country or "Unknown").strip() or "Unknown"
        cnt = int(count)
        result.append(
            {
                "label": label,
                "count": cnt,
                "percentage": round((cnt / total) * 100, 1),
            }
        )
    return result


def get_global_analytics(days: int = 30) -> dict:
    """Compute full aggregate analytics across all links."""
    stats = get_dashboard_stats(days=days)
    recent_clicks = (
        Click.query.order_by(Click.clicked_at.desc()).limit(25).all()
    )
    stats["locations"] = get_location_breakdown(limit=10)
    stats["country_chart"] = _build_distribution(Click.country)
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
        "locations": get_location_breakdown(url_id=url_id, limit=10),
        "country_chart": _build_distribution(Click.country, url_id=url_id),
        "recent_clicks": recent_clicks,
        "days": days,
    }
