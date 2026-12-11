from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required
from models import UserWord

main_bp = Blueprint("main", __name__)
@main_bp.get("/")
def index():
    if current_user.is_authenticated:
        from models import UserLanguage
        if not UserLanguage.query.filter_by(user_id=current_user.id,is_active=True).first():
            return redirect(url_for("placement.languages"))
    return render_template("index.html")

@main_bp.get("/dashboard")
@login_required
def dashboard():
    from models import UserLanguage, UserGoalInterest, UserProgress
    row=UserLanguage.query.filter_by(user_id=current_user.id,is_active=True).first()
    if not row:return redirect(url_for("placement.languages"))
    from .learning_path import get_active_path
    row,states=get_active_path(current_user.id)
    current=next(((unit,progress) for unit,progress in states if progress.is_unlocked and not progress.is_completed),None)
    if current is None:current=next(((unit,progress) for unit,progress in states if progress.is_unlocked),None)
    words=UserWord.query.filter_by(user_id=current_user.id)
    learned_count=words.filter(UserWord.status.in_(['Learning','Needs Review'])).count()
    mastered_count=UserWord.query.filter_by(user_id=current_user.id,status="Mastered").count()
    interests=UserGoalInterest.query.filter_by(user_language_id=row.id).all()
    from .xp import refresh_weekly_xp
    refresh_weekly_xp(current_user)
    return render_template("dashboard.html",row=row,current_unit=current,learned_count=learned_count,mastered_count=mastered_count,interests=interests)
