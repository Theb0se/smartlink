from flask import Blueprint, render_template, request

from app.services import analytics_service

analytics_bp = Blueprint("analytics", __name__)


@analytics_bp.route("/analytics")
def overview():
    days = request.args.get("days", 30, type=int) or 30
    if days not in (7, 14, 30, 90):
        days = 30

    stats = analytics_service.get_global_analytics(days=days)
    return render_template(
        "analytics.html",
        page_title="Analytics",
        stats=stats,
        days=days,
    )
