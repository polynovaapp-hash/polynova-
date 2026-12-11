from datetime import datetime, timezone
from backend import db
class Follow(db.Model):
    __tablename__="follows"
    id=db.Column(db.Integer,primary_key=True); follower_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); followed_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); created_at=db.Column(db.DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),nullable=False)
    follower=db.relationship("User",foreign_keys=[follower_id]); followed=db.relationship("User",foreign_keys=[followed_id]); __table_args__=(db.UniqueConstraint("follower_id","followed_id",name="uq_follow_pair"),db.CheckConstraint("follower_id != followed_id"),)
class Post(db.Model):
    __tablename__="posts"
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); body=db.Column(db.Text,nullable=False); created_at=db.Column(db.DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),nullable=False)
    language_id=db.Column(db.Integer,db.ForeignKey("languages.id",ondelete="SET NULL"),nullable=True,index=True)
    post_type=db.Column(db.String(20),nullable=False,default="note",server_default="note")
    user=db.relationship("User",back_populates="posts"); language=db.relationship("Language")
    comments=db.relationship("Comment",back_populates="post",cascade="all, delete-orphan",order_by="Comment.created_at")
    likes=db.relationship("Like",back_populates="post",cascade="all, delete-orphan")
class Like(db.Model):
    __tablename__="likes"
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); post_id=db.Column(db.Integer,db.ForeignKey("posts.id",ondelete="CASCADE"),nullable=False,index=True); created_at=db.Column(db.DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),nullable=False); user=db.relationship("User"); post=db.relationship("Post",back_populates="likes")
    __table_args__=(db.UniqueConstraint("user_id","post_id",name="uq_like_post_user"),)
class Comment(db.Model):
    __tablename__="comments"
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True); post_id=db.Column(db.Integer,db.ForeignKey("posts.id",ondelete="CASCADE"),nullable=False,index=True); body=db.Column(db.Text,nullable=False); created_at=db.Column(db.DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),nullable=False); user=db.relationship("User"); post=db.relationship("Post",back_populates="comments")
