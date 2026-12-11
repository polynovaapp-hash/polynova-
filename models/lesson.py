from datetime import datetime, timezone
from backend import db
class Unit(db.Model):
    __tablename__="units"
    id=db.Column(db.Integer,primary_key=True); language_id=db.Column(db.Integer,db.ForeignKey("languages.id",ondelete="CASCADE"),nullable=False,index=True); level=db.Column(db.String(2),nullable=False,index=True)
    goal_category=db.Column(db.String(80),nullable=False); order_index=db.Column(db.Integer,nullable=False); title=db.Column(db.String(160),nullable=False); description=db.Column(db.Text)
    language=db.relationship("Language"); lessons=db.relationship("Lesson",back_populates="unit",cascade="all, delete-orphan"); words=db.relationship("Word",back_populates="unit")
    __table_args__=(db.UniqueConstraint("language_id","level","goal_category","order_index",name="uq_unit_sequence"),)
class Lesson(db.Model):
    __tablename__="lessons"
    id=db.Column(db.Integer,primary_key=True); unit_id=db.Column(db.Integer,db.ForeignKey("units.id",ondelete="CASCADE"),nullable=False,index=True); step_type=db.Column(db.String(32),nullable=False); title=db.Column(db.String(160),nullable=False); content_json=db.Column(db.JSON,nullable=False,default=dict)
    unit=db.relationship("Unit",back_populates="lessons")
class AIConversation(db.Model):
    __tablename__="ai_conversations"
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); language_id=db.Column(db.Integer,db.ForeignKey("languages.id"),nullable=False); unit_id=db.Column(db.Integer,db.ForeignKey("units.id",ondelete="SET NULL")); topic=db.Column(db.String(80),nullable=False,default="daily",server_default="daily")
    messages_json=db.Column(db.JSON,nullable=False,default=list); updated_at=db.Column(db.DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc),nullable=False)
    user=db.relationship("User"); language=db.relationship("Language"); unit=db.relationship("Unit")

class LessonProgress(db.Model):
    __tablename__="lesson_progress"
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); lesson_id=db.Column(db.Integer,db.ForeignKey("lessons.id",ondelete="CASCADE"),nullable=False,index=True)
    is_completed=db.Column(db.Boolean,default=False,nullable=False); completed_at=db.Column(db.DateTime(timezone=True)); user=db.relationship("User"); lesson=db.relationship("Lesson")
    __table_args__=(db.UniqueConstraint("user_id","lesson_id",name="uq_user_lesson_progress"),)
