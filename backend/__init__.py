import os
from pathlib import Path
import click
from flask import Flask, session, send_from_directory, request, redirect, url_for
from flask_login import LoginManager, current_user
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import text
from authlib.integrations.flask_client import OAuth
from config import Config

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_DIR = PROJECT_ROOT / "database"
os.makedirs(DATABASE_DIR, exist_ok=True)

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()
oauth = OAuth()

def create_app(config_class=Config):
    app = Flask(__name__, template_folder=str(PROJECT_ROOT / "templates"), static_folder=str(PROJECT_ROOT / "static"))
    app.config.from_object(config_class)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    uri = app.config["SQLALCHEMY_DATABASE_URI"]
    if uri.startswith("sqlite:///"):
        database_file = uri.removeprefix("sqlite:///")
        if database_file != ":memory:":
            database_path = Path(database_file)
            if not database_path.is_absolute():
                database_path = (PROJECT_ROOT / database_path).resolve()
                app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{database_path.as_posix()}"
            os.makedirs(database_path.parent, exist_ok=True)
    db.init_app(app); login_manager.init_app(app); csrf.init_app(app); oauth.init_app(app)
    login_manager.login_view = "auth.login"
    if app.config.get("GOOGLE_CLIENT_ID") and app.config.get("GOOGLE_CLIENT_SECRET"):
        oauth.register(name="google", client_id=app.config["GOOGLE_CLIENT_ID"], client_secret=app.config["GOOGLE_CLIENT_SECRET"], server_metadata_url="https://accounts.google.com/.well-known/openid-configuration", client_kwargs={"scope":"openid email profile"})
    from models import User
    from .auth import auth_bp, admin_auth_bp
    from .main import main_bp
    from .placement_test import placement_bp
    from .learning_path import learning_bp
    from .lessons import lessons_bp
    from .quiz import quiz_bp
    from .unknown_words import unknown_bp
    from .leaderboard import leaderboard_bp
    from .ai_chat import ai_chat_bp
    from .community import community_bp
    from .rooms import rooms_bp
    from .admin import admin_bp
    app.register_blueprint(auth_bp); app.register_blueprint(admin_auth_bp); app.register_blueprint(main_bp); app.register_blueprint(placement_bp)
    app.register_blueprint(learning_bp); app.register_blueprint(lessons_bp); app.register_blueprint(quiz_bp)
    app.register_blueprint(unknown_bp); app.register_blueprint(leaderboard_bp)
    app.register_blueprint(ai_chat_bp)
    app.register_blueprint(community_bp)
    app.register_blueprint(rooms_bp)
    app.register_blueprint(admin_bp)
    @app.get("/service-worker.js")
    def serve_service_worker():
        response = send_from_directory(app.static_folder, "service-worker.js", mimetype="application/javascript", max_age=0)
        response.headers["Service-Worker-Allowed"] = "/"
        response.headers["Cache-Control"] = "no-cache"
        return response
    @app.cli.command("promote-admin")
    @click.argument("email")
    def promote_admin_command(email):
        """Grant admin access to an existing account by email."""
        from click import ClickException, echo
        from sqlalchemy import func
        user = User.query.filter(func.lower(User.email) == email.strip().lower()).first()
        if user is None:
            raise ClickException("No account found for that email.")
        user.is_admin = True
        db.session.commit()
        echo(f"Admin access granted to {user.email}.")
    @app.before_request
    def enforce_account_access():
        endpoint = request.endpoint or ""
        if endpoint in {"static", "serve_service_worker"}:
            return None
        if not current_user.is_authenticated:
            return None
        if not current_user.is_verified:
            if endpoint in {"auth.verify_code", "auth.resend_verification", "auth.logout", "auth.verify_email"}:
                return None
            session["pending_verification_email"] = current_user.email
            return redirect(url_for("auth.verify_code"))
        from .access import is_allowed_admin
        if is_allowed_admin(current_user):
            if endpoint.startswith("admin.") or endpoint in {"auth.logout", "admin_auth.admin_login", "placement.set_explanation_language"}:
                return None
            return redirect(url_for("admin.index"))
        return None
    @app.context_processor
    def inject_translations():
        from .localization import TEXTS, t as translate
        from .access import is_allowed_admin
        from flask_login import current_user
        if current_user.is_authenticated:
            active_lang = current_user.explanation_lang if current_user.explanation_lang in ("en", "tr", "az") else "en"
            session["explanation_lang"] = active_lang
            session["lang"] = active_lang
        else:
            active_lang = session.get("explanation_lang", session.get("lang", "en"))
            if active_lang not in ("en", "tr", "az"):
                active_lang = "en"
            session["explanation_lang"] = active_lang
            session["lang"] = active_lang
        def page_translate(value, lang=None):
            return translate(value, lang or active_lang)
        return {"t": page_translate, "current_lang": active_lang, "explanation_lang": active_lang,
                "translation_dict": TEXTS.get(active_lang, {}),
                "can_admin": is_allowed_admin(current_user)}
    @login_manager.user_loader
    def load_user(user_id): return db.session.get(User, int(user_id))
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:///"):
        with app.app_context():
            db.create_all()
            ensure_sqlite_translation_columns()
    return app

def ensure_sqlite_translation_columns():
    """Add missing SQLite columns safely, preserving existing tables and rows."""
    additions={"words":{"translation_az":"VARCHAR(255)","example_az":"TEXT"},"placement_questions":{"explanation_az":"TEXT"},"quiz_questions":{"explanation_az":"TEXT"},"ai_conversations":{"topic":"VARCHAR(80) NOT NULL DEFAULT 'daily'"},"users":{"bio":"VARCHAR(240) NOT NULL DEFAULT ''","is_admin":"BOOLEAN NOT NULL DEFAULT 0","verification_code_hash":"VARCHAR(255)","code_expires_at":"DATETIME","verification_sent_at":"DATETIME","verification_attempts":"INTEGER NOT NULL DEFAULT 0"},"posts":{"language_id":"INTEGER REFERENCES languages(id) ON DELETE SET NULL","post_type":"VARCHAR(20) NOT NULL DEFAULT 'note'"},"rooms":{"level":"VARCHAR(2) NOT NULL DEFAULT 'A1'","topic":"VARCHAR(120) NOT NULL DEFAULT 'Everyday practice'","is_active":"BOOLEAN NOT NULL DEFAULT 1","max_members":"INTEGER NOT NULL DEFAULT 12"},"room_members":{"last_seen_at":"DATETIME","is_speaking":"BOOLEAN NOT NULL DEFAULT 0"}}
    for table,columns in additions.items():
        existing={row[1] for row in db.session.execute(text(f'PRAGMA table_info("{table}")')).all()}
        for column,column_type in columns.items():
            if column not in existing:
                db.session.execute(text(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {column_type}'))
    db.session.commit()
