from datetime import datetime, timezone
from flask_login import UserMixin
from backend import db
class User(UserMixin, db.Model):
    __tablename__="users"
    id=db.Column(db.Integer,primary_key=True); username=db.Column(db.String(80),unique=True,nullable=False,index=True); email=db.Column(db.String(254),unique=True,nullable=False,index=True)
    password_hash=db.Column(db.String(255)); google_id=db.Column(db.String(255),unique=True,index=True); is_verified=db.Column(db.Boolean,default=False,nullable=False)
    explanation_lang=db.Column(db.String(2),default="en",nullable=False); total_xp=db.Column(db.Integer,default=0,nullable=False); weekly_xp=db.Column(db.Integer,default=0,nullable=False)
    is_admin=db.Column(db.Boolean,default=False,server_default=db.false(),nullable=False,index=True)
    verification_code_hash=db.Column(db.String(255),nullable=True)
    code_expires_at=db.Column(db.DateTime(timezone=True),nullable=True)
    verification_sent_at=db.Column(db.DateTime(timezone=True),nullable=True)
    verification_attempts=db.Column(db.Integer,default=0,server_default="0",nullable=False)
    bio=db.Column(db.String(240),nullable=False,default="")
    created_at=db.Column(db.DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),nullable=False)
    language_links=db.relationship("UserLanguage",back_populates="user",cascade="all, delete-orphan")
    posts=db.relationship("Post",back_populates="user",cascade="all, delete-orphan")
