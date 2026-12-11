from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import secrets
import smtplib
import ssl

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user
from email_validator import EmailNotValidError, validate_email
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from werkzeug.security import check_password_hash, generate_password_hash
from backend import db, oauth
from models import User
from .access import admin_email_allowlist, is_allowed_admin
from .localization import t

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")
admin_auth_bp = Blueprint("admin_auth", __name__)


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


def _local_verification_fallback_enabled():
    return current_app.debug or current_app.testing


def _is_placeholder(value):
    normalized = (value or "").strip().lower()
    return (not normalized or any(marker in normalized for marker in (
        "example.com", "example.org", "your_", "replace", "placeholder",
        "change-me", "changeme", "<", ">",
    )) or normalized in {"username", "password", "smtp.example"})


def _send_verification_code(user, code):
    host = current_app.config.get("SMTP_HOST")
    port = current_app.config.get("SMTP_PORT")
    username = current_app.config.get("SMTP_USER")
    password = current_app.config.get("SMTP_PASSWORD")
    sender = current_app.config.get("SMTP_FROM") or username
    if not any(_is_placeholder(value) for value in (host, username, password, sender)) and port:
        message = EmailMessage()
        locale = user.explanation_lang if user.explanation_lang in {"en", "tr", "az"} else "en"
        subjects = {"en": "Your Polynova verification code", "tr": "Polynova doğrulama kodunuz", "az": "Polynova təsdiq kodunuz"}
        bodies = {
            "en": f"Your Polynova verification code is {code}. It expires in 10 minutes.",
            "tr": f"Polynova doğrulama kodunuz: {code}. Kod 10 dakika içinde geçerliliğini yitirir.",
            "az": f"Polynova təsdiq kodunuz: {code}. Kod 10 dəqiqədən sonra etibarsız olur.",
        }
        message["Subject"] = subjects[locale]
        message["From"] = sender
        message["To"] = user.email
        message.set_content(bodies[locale])
        try:
            with smtplib.SMTP(host, int(port), timeout=15) as smtp:
                smtp.ehlo()
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
                smtp.login(username, password)
                smtp.send_message(message)
            return True
        except (OSError, smtplib.SMTPException, ValueError):
            current_app.logger.exception("Could not send Polynova verification mail")
            return False
    if _local_verification_fallback_enabled():
        current_app.logger.warning("Local Polynova verification code for %s: %s", user.email, code)
    return False


def _issue_verification_code(user):
    code = f"{secrets.randbelow(1_000_000):06d}"
    now = datetime.now(timezone.utc)
    user.verification_code_hash = generate_password_hash(code)
    user.code_expires_at = now + timedelta(minutes=10)
    user.verification_sent_at = now
    user.verification_attempts = 0
    db.session.commit()
    sent = _send_verification_code(user, code)
    if sent:
        session.pop("local_verification_code", None)
    elif _local_verification_fallback_enabled():
        # Development-only convenience; the persistent database value remains hashed.
        session["local_verification_code"] = code
    else:
        session.pop("local_verification_code", None)
    return sent


def make_token(email, purpose):
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=f"palinova-{purpose}").dumps(email)
def read_token(token, purpose, max_age=3600):
    try: return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=f"palinova-{purpose}").loads(token, max_age=max_age)
    except (BadSignature, SignatureExpired): return None

@auth_bp.route("/register", methods=["GET","POST"])
def register():
    if current_user.is_authenticated: return redirect(url_for("main.index"))
    if request.method == "POST":
        username=request.form.get("username","").strip(); email=request.form.get("email","").strip().lower(); password=request.form.get("password","")
        try:
            email = validate_email(email, check_deliverability=False).normalized.lower()
        except EmailNotValidError:
            email = ""
        if not username or not email or len(password)<8: flash(t("A username, valid email and password of at least 8 characters are required."),"error")
        elif User.query.filter(db.or_(User.username==username,User.email==email)).first(): flash(t("That username or email is already registered."),"error")
        else:
            user=User(username=username,email=email,password_hash=generate_password_hash(password),is_verified=False)
            db.session.add(user); db.session.commit()
            session["pending_verification_email"] = user.email
            if _issue_verification_code(user):
                flash(t("Account created. Enter the verification code sent to your email."),"success")
            elif _local_verification_fallback_enabled():
                flash(t("Local verification mode is active. Use the code shown below."), "info")
            else:
                flash(t("Account created. The verification code is ready; configure SMTP to receive it by email."), "info")
            return redirect(url_for("auth.verify_code"))
    return render_template("register.html")

@auth_bp.route("/login", methods=["GET","POST"])
def login():
    if current_user.is_authenticated: return redirect(url_for("main.index"))
    if request.method=="POST":
        user=User.query.filter_by(email=request.form.get("email","").strip().lower()).first()
        if user and user.password_hash and check_password_hash(user.password_hash,request.form.get("password","")):
            if user.is_admin:
                if is_allowed_admin(user):
                    flash(t("Use the separate admin sign-in."),"info")
                    return redirect(url_for("admin_auth.admin_login"))
                flash(t("This administrator account is not on the allowed email list."),"error")
                return redirect(url_for("auth.login"))
            if not user.is_verified:
                session["pending_verification_email"] = user.email
                flash(t("Verify your email before signing in."),"info")
                return redirect(url_for("auth.verify_code"))
            login_user(user,remember=bool(request.form.get("remember"))); return redirect(request.args.get("next") or url_for("main.index"))
        flash(t("Incorrect email or password."),"error")
    return render_template("login.html")


@admin_auth_bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if current_user.is_authenticated and is_allowed_admin(current_user):
        return redirect(url_for("admin.index"))
    if request.method == "POST":
        try:
            email = validate_email(request.form.get("email", "").strip(), check_deliverability=False).normalized.lower()
        except EmailNotValidError:
            email = ""
        if not email.endswith("@gmail.com") or email not in admin_email_allowlist():
            flash(t("This email is not authorized for admin sign-in."), "error")
            return render_template("admin_login.html"), 403
        user = User.query.filter_by(email=email).first()
        if not user or not user.is_admin or not user.password_hash or not check_password_hash(user.password_hash, request.form.get("password", "")):
            flash(t("Admin email or password is incorrect."), "error")
        elif not user.is_verified:
            session["pending_verification_email"] = user.email
            flash(t("Verify your email before signing in."), "info")
            return redirect(url_for("auth.verify_code"))
        else:
            login_user(user, remember=bool(request.form.get("remember")))
            return redirect(url_for("admin.index"))
    return render_template("admin_login.html")


@auth_bp.route("/verify-email", methods=["GET", "POST"])
def verify_code():
    email = session.get("pending_verification_email")
    user = User.query.filter_by(email=email).first() if email else None
    if user is None:
        flash(t("Start by registering or signing in to verify your email."), "info")
        return redirect(url_for("auth.register"))
    if user.is_verified:
        session.pop("pending_verification_email", None)
        login_user(user)
        return redirect(url_for("main.index"))
    if request.method == "POST":
        code = request.form.get("code", "").strip()
        expires = _utc(user.code_expires_at)
        if not user.verification_code_hash or not expires or datetime.now(timezone.utc) >= expires or user.verification_attempts >= 5:
            flash(t("The code has expired. Request a new verification code."), "error")
        elif len(code) != 6 or not code.isdigit() or not check_password_hash(user.verification_code_hash, code):
            user.verification_attempts += 1
            db.session.commit()
            flash(t("That verification code is incorrect."), "error")
        else:
            user.is_verified = True
            user.verification_code_hash = None
            user.code_expires_at = None
            user.verification_sent_at = None
            user.verification_attempts = 0
            db.session.commit()
            session.pop("local_verification_code", None)
            session.pop("pending_verification_email", None)
            login_user(user)
            flash(t("Email verified. Your account is ready."), "success")
            return redirect(url_for("main.index"))
    expires = _utc(user.code_expires_at)
    local_code = session.get("local_verification_code")
    if not _local_verification_fallback_enabled() or not expires or datetime.now(timezone.utc) >= expires:
        local_code = None
    return render_template("verify_email.html", email=email, local_verification_code=local_code)


@auth_bp.post("/resend-verification")
def resend_verification():
    email = session.get("pending_verification_email")
    user = User.query.filter_by(email=email).first() if email else None
    if not user or user.is_verified:
        flash(t("If a pending account matches this session, a new code will be sent."), "info")
        return redirect(url_for("auth.login"))
    sent_at = _utc(user.verification_sent_at)
    if sent_at and datetime.now(timezone.utc) - sent_at < timedelta(seconds=60):
        flash(t("Please wait one minute before requesting another code."), "info")
    elif _issue_verification_code(user):
        flash(t("A new verification code has been sent."), "success")
    elif _local_verification_fallback_enabled():
        flash(t("Local verification mode is active. Use the code shown below."), "info")
    else:
        flash(t("A new verification code was created. Configure SMTP to receive it by email."), "info")
    return redirect(url_for("auth.verify_code"))

@auth_bp.get("/logout")
def logout():
    logout_user(); flash(t("You have been logged out."),"info"); return redirect(url_for("main.index"))

@auth_bp.get("/verify/<token>")
def verify_email(token):
    email=read_token(token,"verify"); user=User.query.filter_by(email=email).first() if email else None
    if user: user.is_verified=True; db.session.commit(); flash(t("Email verified."),"success")
    else: flash(t("The verification link is invalid or expired."),"error")
    return redirect(url_for("main.index"))

@auth_bp.route("/forgot-password",methods=["GET","POST"])
def forgot_password():
    if request.method=="POST":
        email=request.form.get("email","").strip().lower()
        if User.query.filter_by(email=email).first(): flash(t("A reset message will be delivered when email sending is configured."),"info")
        flash(t("If that email exists, reset instructions have been sent."),"info"); return redirect(url_for("auth.login"))
    return render_template("login.html",reset_mode=True)

@auth_bp.route("/reset-password/<token>",methods=["GET","POST"])
def reset_password(token):
    email=read_token(token,"reset"); user=User.query.filter_by(email=email).first() if email else None
    if not user: flash(t("The reset link is invalid or expired."),"error"); return redirect(url_for("auth.forgot_password"))
    if request.method=="POST":
        password=request.form.get("password","")
        if len(password)<8: flash(t("Password must be at least 8 characters."),"error")
        else: user.password_hash=generate_password_hash(password); db.session.commit(); flash(t("Password updated."),"success"); return redirect(url_for("auth.login"))
    return render_template("register.html",reset_mode=True,reset_token=token)

@auth_bp.get("/google")
def google_login():
    if not current_app.config.get("GOOGLE_CLIENT_ID"): flash(t("Google sign-in is not configured."),"error"); return redirect(url_for("auth.login"))
    return oauth.google.authorize_redirect(url_for("auth.google_callback",_external=True))

@auth_bp.get("/google/callback")
def google_callback():
    token=oauth.google.authorize_access_token(); info=token.get("userinfo") or oauth.google.userinfo()
    if not info or not info.get("email"): flash(t("Could not read email from Google."),"error"); return redirect(url_for("auth.login"))
    user=User.query.filter_by(google_id=info["sub"]).first() or User.query.filter_by(email=info["email"].lower()).first()
    if not user: user=User(username=info.get("name",info["email"].split("@")[0])[:80],email=info["email"].lower(),google_id=info["sub"],is_verified=bool(info.get("email_verified"))); db.session.add(user)
    else: user.google_id=info["sub"]; user.is_verified=user.is_verified or bool(info.get("email_verified"))
    db.session.commit(); login_user(user); return redirect(url_for("main.index"))
