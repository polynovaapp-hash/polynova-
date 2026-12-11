from datetime import datetime, timezone
from backend import db
class UserProgress(db.Model):
    __tablename__="user_progress"
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); unit_id=db.Column(db.Integer,db.ForeignKey("units.id",ondelete="CASCADE"),nullable=False,index=True)
    is_unlocked=db.Column(db.Boolean,default=False,nullable=False); is_completed=db.Column(db.Boolean,default=False,nullable=False); completed_at=db.Column(db.DateTime(timezone=True)); user=db.relationship("User"); unit=db.relationship("Unit")
    __table_args__=(db.UniqueConstraint("user_id","unit_id",name="uq_progress_unit"),)
class XPHistory(db.Model):
    __tablename__="xp_history"
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); amount=db.Column(db.Integer,nullable=False); source_type=db.Column(db.String(40),nullable=False); source_ref=db.Column(db.String(120),nullable=False); created_at=db.Column(db.DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),nullable=False)
    user=db.relationship("User"); __table_args__=(db.UniqueConstraint("user_id","source_type","source_ref",name="uq_xp_source_per_user"),)
