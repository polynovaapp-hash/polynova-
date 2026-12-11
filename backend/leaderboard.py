from datetime import datetime,timedelta,timezone
from flask import Blueprint,render_template
from flask_login import current_user,login_required
from sqlalchemy import func
from backend import db
from models import User,UserLanguage,XPHistory

leaderboard_bp=Blueprint("leaderboard",__name__,url_prefix="/leaderboard")
@leaderboard_bp.get("/")
@login_required
def index():
    view=request_view()
    now=datetime.now(timezone.utc);week=(now-timedelta(days=now.weekday())).replace(hour=0,minute=0,second=0,microsecond=0)
    if view=="weekly":
        rows=db.session.query(User,func.coalesce(func.sum(XPHistory.amount),0).label("points")).join(XPHistory).filter(XPHistory.created_at>=week).group_by(User.id).order_by(func.sum(XPHistory.amount).desc(),User.username.asc()).limit(50).all()
    elif view=="language":
        own=UserLanguage.query.filter_by(user_id=current_user.id,is_active=True).first()
        rows=[]
        if own:
            rows=db.session.query(User,User.total_xp.label("points")).join(UserLanguage,UserLanguage.user_id==User.id).filter(UserLanguage.language_id==own.language_id,UserLanguage.is_active.is_(True)).order_by(User.total_xp.desc(),User.username.asc()).limit(50).all()
    else:
        view="global";rows=db.session.query(User,User.total_xp.label("points")).order_by(User.total_xp.desc(),User.username.asc()).limit(50).all()
    return render_template("leaderboard.html",view=view,rows=rows)
def request_view():
    from flask import request
    return request.args.get("view","global") if request.args.get("view") in ("global","weekly","language") else "global"
