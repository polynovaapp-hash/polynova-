from flask import current_app


def admin_email_allowlist():
    configured = current_app.config.get("ADMIN_EMAILS", [])
    if isinstance(configured, str):
        configured = configured.split(",")
    return {str(email).strip().casefold() for email in configured if str(email).strip()}


def is_allowed_admin(user):
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_admin", False):
        return False
    email = (getattr(user, "email", "") or "").strip().casefold()
    return email.endswith("@gmail.com") and email in admin_email_allowlist()
