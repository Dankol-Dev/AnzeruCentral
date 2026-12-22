import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, flash, redirect, request, session, url_for
from extensions import csrf, db, login_manager


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    configured_secret = os.environ.get("SECRET_KEY")
    insecure_secrets = {"dev-change-this-secret", "replace-this-with-a-long-random-value", "test-key"}
    if test_config and test_config.get("TESTING"):
        configured_secret = test_config.get("SECRET_KEY", "test-only-secret")
    elif not configured_secret:
        if os.environ.get("FLASK_DEBUG") == "1":
            configured_secret = secrets.token_hex(32)
        else:
            raise RuntimeError("SECRET_KEY environment variable is required outside Flask debug mode.")
    elif configured_secret in insecure_secrets:
        raise RuntimeError("SECRET_KEY is using an insecure placeholder value.")
    app.config.from_mapping(
        SECRET_KEY=configured_secret,
        SQLALCHEMY_DATABASE_URI=os.environ.get(
            "DATABASE_URL",
            "sqlite:///" + str(Path(app.instance_path) / "anzeru_central.db"),
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=64 * 1024 * 1024,
        UPLOAD_FOLDER=str(Path(app.static_folder) / "uploads"),
        CONTACT_WHATSAPP_URL=os.environ.get("CONTACT_WHATSAPP_URL", "").strip(),
        CONTACT_FACEBOOK_URL=os.environ.get("CONTACT_FACEBOOK_URL", "").strip(),
        CONTACT_EMAIL=os.environ.get("CONTACT_EMAIL", "anzerucentralmw@gmail.com").strip(),
        CONTACT_TELEGRAM_URL=os.environ.get("CONTACT_TELEGRAM_URL", "").strip(),
        CONTACT_CALL_NUMBER=os.environ.get("CONTACT_CALL_NUMBER", "").strip(),
    )
    if test_config:
        app.config.update(test_config)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in or create a free account to explore subjects and lessons."
    login_manager.login_message_category = "info"
    @login_manager.unauthorized_handler
    def unauthorized():
        target = request.full_path
        if target.endswith("?"):
            target = target[:-1]
        if target.startswith("/") and not target.startswith("//"):
            session["redirect_after_login"] = target
        flash(login_manager.login_message, login_manager.login_message_category)
        return redirect(url_for(login_manager.login_view, next=target))
    csrf.init_app(app)

    from models import User

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    from blueprints.auth import auth_bp
    from blueprints.learn import learn_bp
    from blueprints.admin import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(learn_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")

    @app.template_filter("local_datetime")
    def local_datetime(value):
        if not value:
            return ""
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone().strftime("%d %b %Y, %H:%M")

    @app.context_processor
    def inject_now():
        from models import Track

        return {"now": datetime.now(timezone.utc), "Track": Track}

    return app


if os.environ.get("VERCEL") == "1" and not os.environ.get("SECRET_KEY"):
    raise RuntimeError("Set SECRET_KEY in Vercel Project Settings before deploying Anzeru Central.")

app = None
if os.environ.get("SECRET_KEY") or os.environ.get("FLASK_DEBUG") == "1":
    app = create_app()

if __name__ == "__main__":
    app = create_app()
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
