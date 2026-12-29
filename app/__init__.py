import hmac
import secrets
import sqlite3
from pathlib import Path

from flask import Flask, abort, render_template, request, session
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.exceptions import HTTPException

from config import Config

db = SQLAlchemy()


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    """Ensure SQLite enforces foreign key constraints and CASCADE deletes."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def _generate_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def _validate_csrf():
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return
    if not current_app_csrf_enabled():
        return
    session_token = session.get("_csrf_token")
    submitted_token = (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRFToken")
        or request.headers.get("X-CSRF-Token")
    )
    if not session_token or not submitted_token:
        abort(400, description="Missing CSRF token. Please refresh the page and try again.")
    if not hmac.compare_digest(str(session_token), str(submitted_token)):
        abort(400, description="Invalid CSRF token. Please refresh the page and try again.")


def _ensure_sqlite_click_geo_columns():
    """Safely add IP geolocation columns to existing SQLite databases without losing data."""
    if db.engine.dialect.name != "sqlite":
        return
    with db.engine.begin() as conn:
        rows = conn.exec_driver_sql("PRAGMA table_info(clicks)").fetchall()
        existing = {row[1] for row in rows}
        additions = {
            "ip_address": "VARCHAR(64)",
            "country": "VARCHAR(100)",
            "region": "VARCHAR(100)",
            "city": "VARCHAR(100)",
        }
        for col, col_type in additions.items():
            if col not in existing:
                conn.exec_driver_sql(f"ALTER TABLE clicks ADD COLUMN {col} {col_type}")


def current_app_csrf_enabled() -> bool:
    from flask import current_app

    return bool(current_app.config.get("WTF_CSRF_ENABLED", True))


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_class)

    # Ensure instance directory exists for SQLite database & local settings
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    db.init_app(app)

    # Register CSRF protection
    app.before_request(_validate_csrf)

    @app.context_processor
    def inject_globals():
        from app.services.url_service import build_short_url

        return {
            "csrf_token": _generate_csrf_token,
            "app_name": app.config.get("APP_NAME", "SmartLink"),
            "app_version": app.config.get("APP_VERSION", "1.0.0"),
            "build_short_url": build_short_url,
        }

    # Import models before creating tables
    with app.app_context():
        from app.models import click, url  # noqa: F401

        db.create_all()
        _ensure_sqlite_click_geo_columns()

    # Register blueprints
    from app.routes.analytics import analytics_bp
    from app.routes.main import main_bp
    from app.routes.urls import urls_bp

    app.register_blueprint(urls_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(main_bp)  # registered last so /<short_code> acts as fallback

    # Template filters
    @app.template_filter("format_dt")
    def format_dt(value, fmt="%b %d, %Y · %I:%M %p"):
        if value is None:
            return "—"
        return value.strftime(fmt)

    # Error handlers
    @app.errorhandler(404)
    def handle_404(error):
        return render_template("404.html", page_title="Page Not Found"), 404

    @app.errorhandler(400)
    def handle_400(error):
        description = getattr(error, "description", "Bad request.")
        return (
            render_template(
                "404.html",
                page_title="Bad Request",
                error_code=400,
                error_heading="Request Could Not Be Processed",
                error_message=description,
            ),
            400,
        )

    @app.errorhandler(500)
    def handle_500(_error):
        db.session.rollback()
        return render_template("500.html", page_title="Server Error"), 500

    @app.errorhandler(Exception)
    def handle_unexpected(error):
        if isinstance(error, HTTPException):
            return error
        db.session.rollback()
        app.logger.exception("Unhandled application error: %s", error)
        return render_template("500.html", page_title="Server Error"), 500

    # CLI helper commands
    @app.cli.command("init-db")
    def init_db_command():
        """Initialize the local SQLite database tables."""
        db.create_all()
        print(f"Initialized database at: {app.config['SQLALCHEMY_DATABASE_URI']}")

    return app
