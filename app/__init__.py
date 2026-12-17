"""MySpott application factory."""

import hmac
import logging

from flask import Flask, jsonify, render_template, request
from flask_wtf.csrf import CSRFError

from .config import resolve_config, validate_config
from .extensions import csrf, db, limiter, login_manager, migrate


def create_app(config_name=None):
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(resolve_config(config_name))
    validate_config(app.config)
    # Forms stay valid for 8 hours (Flask-WTF's default is only 1 hour).
    app.config.setdefault("WTF_CSRF_TIME_LIMIT", 8 * 60 * 60)

    _configure_logging(app)
    _init_extensions(app)
    _register_blueprints(app)
    _register_error_handlers(app)
    _register_commands(app)
    _register_template_helpers(app)

    app.logger.info(
        "%s started in %s mode", app.config["APP_NAME"], app.config["ENVIRONMENT"]
    )
    return app


def _configure_logging(app):
    level = logging.DEBUG if app.config["DEBUG"] else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    app.logger.setLevel(level)


def _init_extensions(app):
    # Importing the models makes every table known to SQLAlchemy and to migrations.
    from .models import User

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    login_manager.init_app(app)
    limiter.init_app(app)

    # Where people are sent when a page needs a login.
    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "info"

    @login_manager.user_loader
    def load_user(session_id):
        """Turns the text in the login cookie back into a User, or nobody.

        The cookie holds 'user id:password fingerprint'. It stops working when the account is
        deleted or suspended, or when the password has changed since the login.
        """
        parsed = User.parse_session_id(session_id)
        if parsed is None:
            return None
        user_id, fingerprint = parsed

        user = db.session.get(User, user_id)
        if user is None or not user.is_active:
            return None
        if not hmac.compare_digest(
            fingerprint.encode("utf-8"), user.session_fingerprint.encode("utf-8")
        ):
            return None
        return user


def _register_blueprints(app):
    from .api.v1 import api_v1
    from .web import web
    from .web.account import account_bp
    from .web.auth import auth_bp
    from .web.dev import dev_bp, dev_pages_enabled
    from .web.owner import owner_bp

    app.register_blueprint(api_v1)
    app.register_blueprint(web)
    app.register_blueprint(auth_bp)
    app.register_blueprint(account_bp)
    app.register_blueprint(owner_bp)
    if dev_pages_enabled(app.config):
        app.register_blueprint(dev_bp)  # the style guide: never available in production


def _register_error_handlers(app):
    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        return (
            render_template(
                "error.html",
                title="Please try again",
                message="Your form expired or could not be verified. "
                "Go back, reload the page and submit it again.",
            ),
            400,
        )

    @app.errorhandler(403)
    def handle_forbidden(error):
        if request.path.startswith("/api/"):
            return jsonify(error="You do not have access to this."), 403
        return (
            render_template(
                "error.html",
                title="No access",
                message="You do not have permission to open this page.",
            ),
            403,
        )

    @app.errorhandler(429)
    def handle_too_many_requests(error):
        if request.path.startswith("/api/"):
            return jsonify(error="Too many requests. Please wait a few minutes and try again."), 429
        return (
            render_template(
                "error.html",
                title="Too many attempts",
                message="You have tried this too many times. "
                "Please wait a few minutes and try again.",
            ),
            429,
        )

    @app.errorhandler(404)
    def handle_not_found(error):
        if request.path.startswith("/api/"):
            return jsonify(error="Not found."), 404
        return (
            render_template(
                "error.html",
                title="Page not found",
                message="We could not find the page you were looking for.",
            ),
            404,
        )


def _register_commands(app):
    from .cli import register_commands

    register_commands(app)


def _register_template_helpers(app):
    """Small helpers the page templates can use (rupee amounts, listing words)."""
    from .models.user import utc_now
    from .services import listing_options, listing_rules
    from .services.formatting import describe_floor, format_inr

    app.add_template_filter(format_inr, "inr")

    def type_label(code):
        return listing_options.PROPERTY_TYPE_LABELS.get(code, code or "")

    def floor_text(listing):
        return describe_floor(listing.floor_number, listing.total_floors)

    def expiry_text(listing):
        return listing_rules.expiry_text(listing.expires_at, utc_now())

    def status_label(status):
        return listing_rules.STATUS_LABELS.get(status, status)

    def status_badge(status):
        return listing_rules.STATUS_BADGE_CLASSES.get(status, "")

    for helper in (type_label, floor_text, expiry_text, status_label, status_badge):
        app.add_template_global(helper, helper.__name__)