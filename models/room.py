from datetime import datetime, timezone

from backend import db


def utcnow():
    return datetime.now(timezone.utc)


class Room(db.Model):
    __tablename__ = "rooms"
    id = db.Column(db.Integer, primary_key=True)
    host_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    language_id = db.Column(db.Integer, db.ForeignKey("languages.id"), nullable=False, index=True)
    name = db.Column(db.String(140), nullable=False)
    room_type = db.Column(db.String(24), nullable=False, default="voice")
    access_level = db.Column(db.String(16), nullable=False, default="open")
    allows_screen_sharing = db.Column(db.Boolean, default=False, nullable=False)
    level = db.Column(db.String(2), nullable=False, default="A1", server_default="A1")
    topic = db.Column(db.String(120), nullable=False, default="Everyday practice", server_default="Everyday practice")
    is_active = db.Column(db.Boolean, default=True, nullable=False, server_default=db.true(), index=True)
    max_members = db.Column(db.Integer, default=12, nullable=False, server_default="12")
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    host = db.relationship("User")
    language = db.relationship("Language")
    members = db.relationship("RoomMember", back_populates="room", cascade="all, delete-orphan")
    questions = db.relationship("RoomQuizQuestion", back_populates="room", cascade="all, delete-orphan", order_by="RoomQuizQuestion.order_index")
    signals = db.relationship("RoomSignal", back_populates="room", cascade="all, delete-orphan")

    __table_args__ = (
        db.CheckConstraint("room_type IN ('voice','quiz')"),
        db.CheckConstraint("access_level IN ('open','invite')"),
        db.CheckConstraint("level IN ('A1','A2','B1','B2','C1','C2')"),
        db.CheckConstraint("max_members BETWEEN 2 AND 50"),
    )


class RoomMember(db.Model):
    __tablename__ = "room_members"
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    joined_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    last_seen_at = db.Column(db.DateTime(timezone=True), nullable=True)
    voice_enabled = db.Column(db.Boolean, default=False, nullable=False)
    is_speaking = db.Column(db.Boolean, default=False, nullable=False)
    screen_share_allowed = db.Column(db.Boolean, default=False, nullable=False)

    room = db.relationship("Room", back_populates="members")
    user = db.relationship("User")

    __table_args__ = (db.UniqueConstraint("room_id", "user_id", name="uq_room_member"),)


class RoomQuizBankQuestion(db.Model):
    """Admin-authored source questions copied into new quiz rooms."""
    __tablename__ = "room_quiz_bank_questions"
    id = db.Column(db.Integer, primary_key=True)
    language_id = db.Column(db.Integer, db.ForeignKey("languages.id", ondelete="CASCADE"), nullable=False, index=True)
    level = db.Column(db.String(2), nullable=False, index=True)
    question_text = db.Column(db.Text, nullable=False)
    options_json = db.Column(db.JSON, nullable=False)
    correct_answer = db.Column(db.String(255), nullable=False)
    explanation_en = db.Column(db.Text)
    explanation_tr = db.Column(db.Text)
    explanation_az = db.Column(db.Text)
    language = db.relationship("Language")
    __table_args__ = (
        db.UniqueConstraint("language_id", "level", "question_text", name="uq_room_quiz_bank_question"),
        db.CheckConstraint("level IN ('A1','A2','B1','B2','C1','C2')"),
    )


class RoomQuizQuestion(db.Model):
    __tablename__ = "room_quiz_questions"
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    level = db.Column(db.String(2), nullable=False)
    question_text = db.Column(db.Text, nullable=False)
    options_json = db.Column(db.JSON, nullable=False)
    correct_answer = db.Column(db.String(255), nullable=False)
    explanation_en = db.Column(db.Text)
    explanation_tr = db.Column(db.Text)
    explanation_az = db.Column(db.Text)
    order_index = db.Column(db.Integer, nullable=False)

    room = db.relationship("Room", back_populates="questions")
    answers = db.relationship("RoomQuizAnswer", back_populates="question", cascade="all, delete-orphan")

    __table_args__ = (db.UniqueConstraint("room_id", "order_index", name="uq_room_question_order"),)


class RoomQuizAnswer(db.Model):
    __tablename__ = "room_quiz_answers"
    id = db.Column(db.Integer, primary_key=True)
    room_question_id = db.Column(db.Integer, db.ForeignKey("room_quiz_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    answer = db.Column(db.String(255), nullable=False)
    is_correct = db.Column(db.Boolean, nullable=False)
    answered_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    question = db.relationship("RoomQuizQuestion", back_populates="answers")
    user = db.relationship("User")

    __table_args__ = (db.UniqueConstraint("room_question_id", "user_id", name="uq_room_quiz_answer"),)


class RoomSignal(db.Model):
    __tablename__ = "room_signals"
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    signal_type = db.Column(db.String(12), nullable=False)
    payload_json = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    room = db.relationship("Room", back_populates="signals")
    sender = db.relationship("User", foreign_keys=[sender_id])
    recipient = db.relationship("User", foreign_keys=[recipient_id])

    __table_args__ = (db.CheckConstraint("signal_type IN ('offer','answer','ice')"),)


class StudyClass(db.Model):
    __tablename__ = "study_classes"
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text)
    scheduled_at = db.Column(db.DateTime(timezone=True))

    room = db.relationship("Room")
    teacher = db.relationship("User")
