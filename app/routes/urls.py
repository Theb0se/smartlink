from datetime import timedelta

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from sqlalchemy import func, or_

from app import db
from app.models.click import Click
from app.models.url import URL, utcnow_naive
from app.services import analytics_service, qr_service, url_service
from app.services.qr_service import QRGenerationError
from app.services.url_service import URLValidationError

urls_bp = Blueprint("urls", __name__)


@urls_bp.route("/links")
def list_links():
    search = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "all").strip().lower()
    sort_by = request.args.get("sort", "newest").strip().lower()
    page = max(1, request.args.get("page", 1, type=int) or 1)
    per_page = current_app.config.get("LINKS_PER_PAGE", 10)
    now = utcnow_naive()

    query = (
        db.session.query(URL, func.count(Click.id).label("click_count"))
        .outerjoin(Click, URL.id == Click.url_id)
        .group_by(URL.id)
    )

    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                URL.title.ilike(pattern),
                URL.original_url.ilike(pattern),
                URL.short_code.ilike(pattern),
            )
        )

    if status_filter == "active":
        query = query.filter(
            URL.is_active.is_(True),
            or_(URL.expires_at.is_(None), URL.expires_at > now),
        )
    elif status_filter == "inactive":
        query = query.filter(
            or_(
                URL.is_active.is_(False),
                URL.expires_at <= now,
            )
        )
    elif status_filter == "expired":
        query = query.filter(URL.expires_at.isnot(None), URL.expires_at <= now)

    if sort_by == "oldest":
        query = query.order_by(URL.created_at.asc())
    elif sort_by == "clicks_desc":
        query = query.order_by(func.count(Click.id).desc(), URL.created_at.desc())
    elif sort_by == "clicks_asc":
        query = query.order_by(func.count(Click.id).asc(), URL.created_at.desc())
    else:
        sort_by = "newest"
        query = query.order_by(URL.created_at.desc())

    total_items = query.count()
    total_pages = max(1, (total_items + per_page - 1) // per_page)
    page = min(page, total_pages)
    rows = query.offset((page - 1) * per_page).limit(per_page).all()

    links = [{"url": url_obj, "click_count": int(cnt)} for url_obj, cnt in rows]

    return render_template(
        "links.html",
        page_title="My Links",
        links=links,
        search=search,
        status_filter=status_filter,
        sort_by=sort_by,
        page=page,
        total_pages=total_pages,
        total_items=total_items,
    )


@urls_bp.route("/links/new", methods=["GET", "POST"])
def create_link():
    created_url = None
    form_data = {
        "original_url": "",
        "title": "",
        "custom_code": "",
        "expires_at": "",
    }

    settings = url_service.load_settings()
    default_expiry_value = ""
    if int(settings.get("default_expiry_days", 0) or 0) > 0:
        dt = utcnow_naive() + timedelta(days=int(settings["default_expiry_days"]))
        default_expiry_value = dt.strftime("%Y-%m-%dT%H:%M")

    if request.method == "POST":
        form_data["original_url"] = request.form.get("original_url", "").strip()
        form_data["title"] = request.form.get("title", "").strip()
        form_data["custom_code"] = request.form.get("custom_code", "").strip()
        form_data["expires_at"] = request.form.get("expires_at", "").strip()

        source_page = request.form.get("source", "")

        try:
            expires_at = url_service.parse_expiration(form_data["expires_at"])
            created_url = url_service.create_short_url(
                original_url=form_data["original_url"],
                title=form_data["title"],
                custom_code=form_data["custom_code"] or None,
                expires_at=expires_at,
            )
            short_full = url_service.build_short_url(created_url.short_code)
            flash(f"Short link created successfully: {short_full}", "success")
            if source_page == "dashboard":
                return redirect(url_for("urls.link_details", url_id=created_url.id))
            return render_template(
                "create_link.html",
                page_title="Create Short Link",
                created_url=created_url,
                form_data={"original_url": "", "title": "", "custom_code": "", "expires_at": ""},
                default_expiry_value=default_expiry_value,
            )
        except URLValidationError as exc:
            flash(str(exc), "danger")
            if source_page == "dashboard":
                return redirect(url_for("main.dashboard"))
        except Exception:
            db.session.rollback()
            flash("An unexpected error occurred while creating the short link.", "danger")
            if source_page == "dashboard":
                return redirect(url_for("main.dashboard"))

    return render_template(
        "create_link.html",
        page_title="Create Short Link",
        created_url=created_url,
        form_data=form_data,
        default_expiry_value=default_expiry_value,
    )


@urls_bp.route("/links/<int:url_id>")
def link_details(url_id: int):
    url_obj = db.session.get(URL, url_id)
    if url_obj is None:
        abort(404)

    days = request.args.get("days", 30, type=int) or 30
    if days not in (7, 14, 30, 90):
        days = 30

    analytics = analytics_service.get_link_analytics(url_id=url_obj.id, days=days)
    return render_template(
        "link_details.html",
        page_title=url_obj.title or f"Link /{url_obj.short_code}",
        url_obj=url_obj,
        analytics=analytics,
        days=days,
    )


@urls_bp.route("/links/<int:url_id>/toggle", methods=["POST"])
def toggle_link(url_id: int):
    url_obj = db.session.get(URL, url_id)
    if url_obj is None:
        abort(404)

    try:
        url_obj.is_active = not bool(url_obj.is_active)
        db.session.commit()
        status_text = "activated" if url_obj.is_active else "deactivated"
        flash(f"Link '/{url_obj.short_code}' has been {status_text}.", "success")
    except Exception:
        db.session.rollback()
        flash("Could not update link status. Please try again.", "danger")

    next_url = request.form.get("next") or request.referrer
    if next_url and next_url.startswith("/"):
        return redirect(next_url)
    return redirect(url_for("urls.list_links"))


@urls_bp.route("/links/<int:url_id>/delete", methods=["POST"])
def delete_link(url_id: int):
    url_obj = db.session.get(URL, url_id)
    if url_obj is None:
        abort(404)

    code = url_obj.short_code
    try:
        db.session.delete(url_obj)
        db.session.commit()
        flash(f"Link '/{code}' and its click history were deleted.", "success")
    except Exception:
        db.session.rollback()
        flash("Could not delete link. Please try again.", "danger")

    return redirect(url_for("urls.list_links"))


@urls_bp.route("/links/<int:url_id>/qr")
def link_qr(url_id: int):
    url_obj = db.session.get(URL, url_id)
    if url_obj is None:
        abort(404)

    download = request.args.get("download", "0") == "1"
    target_short_url = url_service.build_short_url(url_obj.short_code)
    try:
        png_buffer = qr_service.generate_qr_png(target_short_url)
    except QRGenerationError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("urls.link_details", url_id=url_id))

    return send_file(
        png_buffer,
        mimetype="image/png",
        as_attachment=download,
        download_name=f"smartlink-{url_obj.short_code}.png",
    )
