from datetime import datetime, timezone
from backend import db
class PlacementQuestion(db.Model):
    __tablename__="placement_questions"
    id=db.Column(db.Integer,primary_key=True); language_id=db.Column(db.Integer,db.ForeignKey("languages.id",ondelete="CASCADE"),nullable=False,index=True); level=db.Column(db.String(2),nullable=False,index=True); question_text=db.Column(db.Text,nullable=False)
    options_json=db.Column(db.JSON,nullable=False); correct_answer=db.Column(db.String(255),nullable=False); explanation_en=db.Column(db.Text); explanation_tr=db.Column(db.Text); explanation_az=db.Column(db.Text,nullable=True); language=db.relationship("Language")
    __table_args__=(db.UniqueConstraint("language_id","level","question_text",name="uq_placement_item"),)
class PlacementResult(db.Model):
    __tablename__="placement_results"
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); user_language_id=db.Column(db.Integer,db.ForeignKey("user_languages.id",ondelete="CASCADE"),nullable=False,index=True)
    starting_level=db.Column(db.String(2),nullable=False); final_level=db.Column(db.String(2),nullable=False); score=db.Column(db.Integer,nullable=False); question_count=db.Column(db.Integer,nullable=False); completed_at=db.Column(db.DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),nullable=False)
    user=db.relationship("User"); user_language=db.relationship("UserLanguage")
class QuizQuestion(db.Model):
    __tablename__="quiz_questions"
    id=db.Column(db.Integer,primary_key=True); unit_id=db.Column(db.Integer,db.ForeignKey("units.id",ondelete="CASCADE"),nullable=False,index=True); question_text=db.Column(db.Text,nullable=False); options_json=db.Column(db.JSON,nullable=False); correct_answer=db.Column(db.String(255),nullable=False); explanation_en=db.Column(db.Text); explanation_tr=db.Column(db.Text); explanation_az=db.Column(db.Text,nullable=True)
    unit=db.relationship("Unit")
class QuizResult(db.Model):
    __tablename__="quiz_results"
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); unit_id=db.Column(db.Integer,db.ForeignKey("units.id",ondelete="CASCADE"),nullable=False,index=True); score=db.Column(db.Integer,nullable=False); total_questions=db.Column(db.Integer,nullable=False); completed_at=db.Column(db.DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),nullable=False)
    user=db.relationship("User"); unit=db.relationship("Unit")
