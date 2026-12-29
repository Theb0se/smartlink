import socket

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.models.url import URL
from app.services import analytics_service, url_service
from app.services.url_service import URLValidationError

main_bp = Blueprint("main", __name__)


def _local_ip() -> str:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except OSError:
        return "127.0.0.1"


@main_bp.route("/")
def dashboard():
    stats = analytics_service.get_dashboard_stats(days=14)
    return render_template(
        "dashboard.html",
        page_title="Overview",
        stats=stats,
    )


@main_bp.route("/settings", methods=["GET", "POST"])
def settings():
    current_settings = url_service.load_settings()
    if request.method == "POST":
        base_url = request.form.get("base_url", "")
        default_code_length = request.form.get("default_code_length", 6)
        default_expiry_days = request.form.get("default_expiry_days", 0)
        try:
            url_service.save_settings(
                base_url=base_url,
                default_code_length=default_code_length,
                default_expiry_days=default_expiry_days,
            )
            flash("Settings saved successfully.", "success")
            return redirect(url_for("main.settings"))
        except URLValidationError as exc:
            flash(str(exc), "danger")
            current_settings = {
                "base_url": base_url,
                "default_code_length": default_code_length,
                "default_expiry_days": default_expiry_days,
            }

    detected_ip = _local_ip()
    suggested_lan_url = f"http://{detected_ip}:{request.host.split(':')[-1] if ':' in request.host else '5000'}"
    return render_template(
        "settings.html",
        page_title="Settings",
        settings=current_settings,
        suggested_lan_url=suggested_lan_url,
    )


@main_bp.route("/about")
def about():
    return render_template(
        "about.html",
        page_title="About SmartLink",
    )


@main_bp.route("/health")
def health():
    return {"status": "ok", "app": "SmartLink"}, 200


@main_bp.route("/<short_code>")
def redirect_short_url(short_code: str):
    """Resolve a short code, validate status/expiration, log click, and redirect."""
    if not short_code or len(short_code) > 32:
        return render_template("404.html", page_title="Link Not Found"), 404

    url_obj = URL.query.filter_by(short_code=short_code).first()
    if url_obj is None:
        return (
            render_template(
                "404.html",
                page_title="Short Link Not Found",
                error_code=404,
                error_heading="Short link not found",
                error_message=f"No SmartLink exists for code '/{short_code}'. It may have been deleted or typed incorrectly.",
            ),
            404,
        )

    if url_obj.is_expired:
        return (
            render_template(
                "link_unavailable.html",
                page_title="Link Expired",
                reason="expired",
                url_obj=url_obj,
            ),
            410,
        )

    if not url_obj.is_active:
        return (
            render_template(
                "link_unavailable.html",
                page_title="Link Disabled",
                reason="inactive",
                url_obj=url_obj,
            ),
            410,
        )

    # Record click analytics without letting minor logging issues break redirection
    try:
        analytics_service.record_click(
            url_obj=url_obj,
            user_agent_string=request.headers.get("User-Agent"),
            ip_address=analytics_service.get_client_ip(request),
        )
    except Exception:
        pass

    # Use HTTP 302 (Found) so browsers always re-hit SmartLink and click counts stay accurate
    return redirect(url_obj.original_url, code=302)
