from datetime import datetime, timedelta, timezone
from sqlalchemy import func
from backend import db
from models import XPHistory

XP_VALUES = {"new_word": 5, "task": 2, "unit_quiz": 30, "mastered_word": 5}

def refresh_weekly_xp(user):
    now = datetime.now(timezone.utc)
    week_start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    weekly = db.session.query(func.coalesce(func.sum(XPHistory.amount), 0)).filter(XPHistory.user_id == user.id, XPHistory.created_at >= week_start).scalar()
    user.weekly_xp = int(weekly or 0)
    return user.weekly_xp

def award_xp(user, source_type, source_ref, amount=None):
    """Award each user/source pair once and maintain total and current UTC-week XP."""
    value = amount if amount is not None else XP_VALUES[source_type]
    if value <= 0:
        return False
    source_ref = str(source_ref)
    existing = XPHistory.query.filter_by(user_id=user.id, source_type=source_type, source_ref=source_ref).first()
    if existing:
        refresh_weekly_xp(user)
        return False
    db.session.add(XPHistory(user_id=user.id, amount=value, source_type=source_type, source_ref=source_ref))
    user.total_xp = (user.total_xp or 0) + value
    db.session.flush()
    refresh_weekly_xp(user)
    return True
