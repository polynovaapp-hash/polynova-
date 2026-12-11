from datetime import datetime, timezone
from backend import db
class Word(db.Model):
    __tablename__="words"
    id=db.Column(db.Integer,primary_key=True); language_id=db.Column(db.Integer,db.ForeignKey("languages.id",ondelete="CASCADE"),nullable=False,index=True); unit_id=db.Column(db.Integer,db.ForeignKey("units.id",ondelete="CASCADE"),nullable=False,index=True)
    term=db.Column(db.String(120),nullable=False); phonetic=db.Column(db.String(120)); translation_en=db.Column(db.String(255),nullable=False); translation_tr=db.Column(db.String(255),nullable=False); translation_az=db.Column(db.String(255),nullable=True); example_sentence=db.Column(db.Text); example_en=db.Column(db.Text); example_tr=db.Column(db.Text); example_az=db.Column(db.Text,nullable=True)
    language=db.relationship("Language"); unit=db.relationship("Unit",back_populates="words")
    __table_args__=(db.UniqueConstraint("language_id","unit_id","term",name="uq_word_unit_term"),)
class UserWord(db.Model):
    __tablename__="user_words"
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); word_id=db.Column(db.Integer,db.ForeignKey("words.id",ondelete="CASCADE"),nullable=False,index=True)
    status=db.Column(db.String(20),default="New",nullable=False); correct_streak=db.Column(db.Integer,default=0,nullable=False); wrong_count=db.Column(db.Integer,default=0,nullable=False)
    next_review_at=db.Column(db.DateTime(timezone=True)); mastered_at=db.Column(db.DateTime(timezone=True)); user=db.relationship("User"); word=db.relationship("Word")
    __table_args__=(db.UniqueConstraint("user_id","word_id",name="uq_user_word"),db.CheckConstraint("status IN ('New','Learning','Needs Review','Mastered')"),)
