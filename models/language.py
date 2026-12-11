from backend import db
class Language(db.Model):
    __tablename__="languages"
    id=db.Column(db.Integer,primary_key=True); code=db.Column(db.String(2),unique=True,nullable=False); name=db.Column(db.String(80),nullable=False); flag_emoji=db.Column(db.String(16),nullable=False)
class UserLanguage(db.Model):
    __tablename__="user_languages"
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); language_id=db.Column(db.Integer,db.ForeignKey("languages.id",ondelete="CASCADE"),nullable=False,index=True)
    current_level=db.Column(db.String(2),default="A1",nullable=False); primary_goal=db.Column(db.String(120)); is_active=db.Column(db.Boolean,default=True,nullable=False)
    user=db.relationship("User",back_populates="language_links"); language=db.relationship("Language")
    __table_args__=(db.UniqueConstraint("user_id","language_id",name="uq_user_language"),db.CheckConstraint("current_level IN ('A1','A2','B1','B2','C1','C2')"),)
class UserGoalInterest(db.Model):
    __tablename__="user_goal_interests"
    id=db.Column(db.Integer,primary_key=True); user_language_id=db.Column(db.Integer,db.ForeignKey("user_languages.id",ondelete="CASCADE"),nullable=False,index=True); goal=db.Column(db.String(80),nullable=False)
    user_language=db.relationship("UserLanguage"); __table_args__=(db.UniqueConstraint("user_language_id","goal",name="uq_goal_interest"),)
