"""Polynova Rooms: authenticated voice and quiz rooms with scoped signaling."""
from datetime import datetime, timedelta, timezone
import json

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload

from backend import db
from models import (
    Language, Room, RoomMember, RoomQuizAnswer, RoomQuizBankQuestion,
    RoomQuizQuestion, RoomSignal, UserLanguage, Word,
)
from .localization import localized_explanation, t, translate_option
from .xp import award_xp

rooms_bp = Blueprint("rooms", __name__, url_prefix="/rooms")
LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")
ROOM_TYPES = {"voice", "quiz"}
MAX_ROOM_QUESTIONS = 5
MEMBER_TTL = timedelta(seconds=100)
SIGNAL_MAX_BYTES = 150_000


def _say(message, category="info"):
    flash(t(message, current_user.explanation_lang), category)


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


def _expire_members(room_id=None):
    """Drop members whose page stopped heartbeating; explicit leave is immediate."""
    now = datetime.now(timezone.utc)
    query = RoomMember.query.join(Room).filter(Room.is_active.is_(True))
    if room_id is not None:
        query = query.filter(RoomMember.room_id == room_id)
    expired = []
    for member in query.all():
        seen = _utc(member.last_seen_at or member.joined_at)
        if seen and now - seen > MEMBER_TTL:
            expired.append(member)
    for member in expired:
        db.session.delete(member)
    if expired:
        db.session.flush()
    return len(expired)


def _room_or_404(room_id, active=True):
    room = db.session.get(Room, room_id)
    if room is None or (active and not room.is_active):
        abort(404)
    return room


def _member_or_403(room_id):
    member = RoomMember.query.filter_by(room_id=room_id, user_id=current_user.id).first()
    if member is None:
        abort(403)
    return member


def _active_language_links():
    return UserLanguage.query.options(joinedload(UserLanguage.language)).filter_by(
        user_id=current_user.id
    ).order_by(UserLanguage.is_active.desc()).all()


def _create_room_questions(room, language):
    existing = RoomQuizBankQuestion.query.filter_by(language_id=language.id, level=room.level).order_by(
        RoomQuizBankQuestion.id.asc()
    ).limit(MAX_ROOM_QUESTIONS).all()
    entries = []
    for question in existing:
        options = question.options_json if isinstance(question.options_json, list) else []
        if len(options) < 2 or not question.correct_answer:
            continue
        entries.append(RoomQuizQuestion(
            room=room, level=room.level, question_text=question.question_text,
            options_json=options, correct_answer=question.correct_answer,
            explanation_en=question.explanation_en, explanation_tr=question.explanation_tr,
            explanation_az=getattr(question, "explanation_az", None), order_index=len(entries),
        ))
    db.session.add_all(entries)


def _localized_option(value, language, locale):
    words = Word.query.filter_by(language_id=language.id).all()
    if locale == "en":
        return value
    return translate_option(value, locale, words)


@rooms_bp.get("/")
@login_required
def index():
    _expire_members()
    rooms = Room.query.options(joinedload(Room.language), joinedload(Room.host), selectinload(Room.members)).filter_by(
        is_active=True, access_level="open"
    ).order_by(Room.created_at.desc()).limit(100).all()
    db.session.commit()
    return render_template("rooms.html", rooms=rooms, languages=_active_language_links(), levels=LEVELS)


@rooms_bp.post("/create")
@login_required
def create_room():
    name = request.form.get("name", "").strip()
    topic = request.form.get("topic", "").strip()
    language_id = request.form.get("language_id", type=int)
    room_type = request.form.get("room_type", "voice")
    level = request.form.get("level", "A1")
    if not name or len(name) > 140 or not topic or len(topic) > 120:
        _say("Enter a room name and topic within the character limits.", "error")
        return redirect(url_for("rooms.index"))
    if room_type not in ROOM_TYPES or level not in LEVELS:
        abort(400)
    language = Language.query.join(UserLanguage, UserLanguage.language_id == Language.id).filter(
        UserLanguage.user_id == current_user.id, Language.id == language_id
    ).first()
    if language is None:
        abort(400)
    sharing = request.form.get("allows_screen_sharing") == "on"
    room = Room(
        host_id=current_user.id, language_id=language.id, name=name, topic=topic,
        room_type=room_type, level=level, access_level="open",
        allows_screen_sharing=sharing, max_members=12,
    )
    db.session.add(room)
    db.session.flush()
    member = RoomMember(
        room_id=room.id, user_id=current_user.id, voice_enabled=False,
        screen_share_allowed=sharing, last_seen_at=datetime.now(timezone.utc),
    )
    db.session.add(member)
    if room_type == "quiz":
        _create_room_questions(room, language)
    db.session.commit()
    _say("Room created. You joined as its host.", "success")
    return redirect(url_for("rooms.detail", room_id=room.id))


@rooms_bp.post("/<int:room_id>/join")
@login_required
def join(room_id):
    room = _room_or_404(room_id)
    _expire_members(room.id)
    member = RoomMember.query.filter_by(room_id=room.id, user_id=current_user.id).first()
    if member is None:
        count = RoomMember.query.filter_by(room_id=room.id).count()
        if count >= room.max_members:
            _say("This room is full.", "error")
            return redirect(url_for("rooms.index"))
        member = RoomMember(room_id=room.id, user_id=current_user.id, voice_enabled=False,
                            last_seen_at=datetime.now(timezone.utc))
        db.session.add(member)
    else:
        member.last_seen_at = datetime.now(timezone.utc)
    db.session.commit()
    return redirect(url_for("rooms.detail", room_id=room.id))


@rooms_bp.get("/<int:room_id>")
@login_required
def detail(room_id):
    room = _room_or_404(room_id)
    member = _member_or_403(room.id)
    member.voice_enabled = False
    member.is_speaking = False
    member.last_seen_at = datetime.now(timezone.utc)
    db.session.flush()
    _expire_members(room.id)
    db.session.commit()
    members = RoomMember.query.options(joinedload(RoomMember.user)).filter_by(room_id=room.id).order_by(
        RoomMember.joined_at.asc()
    ).all()
    cursor = db.session.query(func.coalesce(func.max(RoomSignal.id), 0)).filter_by(room_id=room.id).scalar()
    current_question = None
    question_options = []
    question_explanation = None
    answered_ids = set()
    score_by_user = {}
    completed_users = set()
    if room.room_type == "quiz":
        answers = RoomQuizAnswer.query.join(RoomQuizQuestion).filter(RoomQuizQuestion.room_id == room.id).all()
        answered_ids = {answer.room_question_id for answer in answers if answer.user_id == current_user.id}
        score_by_user = {}
        for answer in answers:
            score_by_user[answer.user_id] = score_by_user.get(answer.user_id, 0) + int(answer.is_correct)
        question_count = RoomQuizQuestion.query.filter_by(room_id=room.id).count()
        completed_users = {
            user_id for user_id, count in db.session.query(RoomQuizAnswer.user_id, func.count(RoomQuizAnswer.id))
            .join(RoomQuizQuestion).filter(RoomQuizQuestion.room_id == room.id)
            .group_by(RoomQuizAnswer.user_id).having(func.count(RoomQuizAnswer.id) >= question_count).all()
        } if question_count else set()
        current_question = RoomQuizQuestion.query.filter_by(room_id=room.id).filter(
            RoomQuizQuestion.id.notin_(answered_ids or {-1})
        ).order_by(RoomQuizQuestion.order_index).first()
        if current_question:
            question_options = [
                _localized_option(option, room.language, current_user.explanation_lang)
                for option in current_question.options_json
            ]
            question_explanation = localized_explanation(current_question, current_user.explanation_lang)
    return render_template(
        "room_detail.html", room=room, member=member, members=members,
        initial_signal_cursor=cursor or 0, current_question=current_question,
        question_options=question_options, question_explanation=question_explanation,
        question_count=RoomQuizQuestion.query.filter_by(room_id=room.id).count(),
        answered_count=len(answered_ids), score_by_user=score_by_user,
        completed_users=completed_users,
    )


@rooms_bp.post("/<int:room_id>/leave")
@login_required
def leave(room_id):
    room = _room_or_404(room_id)
    member = _member_or_403(room.id)
    db.session.delete(member)
    db.session.flush()
    if room.host_id == current_user.id:
        successor = RoomMember.query.filter_by(room_id=room.id).order_by(RoomMember.joined_at.asc()).first()
        if successor:
            room.host_id = successor.user_id
        else:
            room.is_active = False
    db.session.commit()
    _say("You left the room.", "success")
    return redirect(url_for("rooms.index"))


@rooms_bp.post("/<int:room_id>/close")
@login_required
def close(room_id):
    room = _room_or_404(room_id)
    if room.host_id != current_user.id:
        abort(403)
    room.is_active = False
    RoomMember.query.filter_by(room_id=room.id).delete(synchronize_session=False)
    db.session.commit()
    _say("The room has been closed.", "success")
    return redirect(url_for("rooms.index"))


@rooms_bp.post("/<int:room_id>/sharing")
@login_required
def toggle_room_sharing(room_id):
    room = _room_or_404(room_id)
    if room.host_id != current_user.id:
        abort(403)
    room.allows_screen_sharing = not room.allows_screen_sharing
    if room.allows_screen_sharing:
        host_member = RoomMember.query.filter_by(room_id=room.id, user_id=current_user.id).first()
        if host_member:
            host_member.screen_share_allowed = True
    else:
        RoomMember.query.filter_by(room_id=room.id).update({"screen_share_allowed": False})
    db.session.commit()
    _say("Screen sharing permission updated.", "success")
    return redirect(url_for("rooms.detail", room_id=room.id))


@rooms_bp.post("/<int:room_id>/members/<int:member_id>/sharing")
@login_required
def toggle_member_sharing(room_id, member_id):
    room = _room_or_404(room_id)
    if room.host_id != current_user.id:
        abort(403)
    member = RoomMember.query.filter_by(id=member_id, room_id=room.id).first_or_404()
    if not room.allows_screen_sharing:
        _say("Enable room screen sharing first.", "error")
    else:
        member.screen_share_allowed = not member.screen_share_allowed
        _say("Screen sharing permission updated.", "success")
    db.session.commit()
    return redirect(url_for("rooms.detail", room_id=room.id))


@rooms_bp.post("/<int:room_id>/voice")
@login_required
def voice_state(room_id):
    room = _room_or_404(room_id)
    member = _member_or_403(room.id)
    data = request.get_json(silent=True) or {}
    member.voice_enabled = bool(data.get("enabled"))
    member.is_speaking = bool(data.get("speaking")) and member.voice_enabled
    member.last_seen_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify(ok=True)


@rooms_bp.get("/<int:room_id>/state")
@login_required
def room_state(room_id):
    room = _room_or_404(room_id)
    member = _member_or_403(room.id)
    _expire_members(room.id)
    member.last_seen_at = datetime.now(timezone.utc)
    db.session.commit()
    members = RoomMember.query.options(joinedload(RoomMember.user)).filter_by(room_id=room.id).all()
    quiz_total = RoomQuizQuestion.query.filter_by(room_id=room.id).count() if room.room_type == "quiz" else 0
    quiz_scores = {}
    if quiz_total:
        quiz_scores = {
            user_id: score for user_id, score in db.session.query(
                RoomQuizAnswer.user_id, func.sum(RoomQuizAnswer.is_correct.cast(db.Integer))
            ).join(RoomQuizQuestion).filter(RoomQuizQuestion.room_id == room.id)
            .group_by(RoomQuizAnswer.user_id).all()
        }
    return jsonify(members=[{
        "id": row.user_id, "username": row.user.username,
        "voice_enabled": row.voice_enabled, "is_speaking": row.is_speaking,
        "screen_share_allowed": row.screen_share_allowed,
        "is_host": row.user_id == room.host_id,
        "score": int(quiz_scores.get(row.user_id, 0) or 0), "quiz_total": quiz_total,
    } for row in members])


@rooms_bp.post("/<int:room_id>/signals")
@login_required
def send_signal(room_id):
    room = _room_or_404(room_id)
    sender = _member_or_403(room.id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    signal_type = data.get("type")
    recipient_id = data.get("recipient_id")
    payload = data.get("payload")
    if signal_type not in {"offer", "answer", "ice"} or not isinstance(recipient_id, int) or not isinstance(payload, dict):
        abort(400)
    if recipient_id == current_user.id or not RoomMember.query.filter_by(room_id=room.id, user_id=recipient_id).first():
        abort(400)
    if len(json.dumps(payload, separators=(",", ":"))) > SIGNAL_MAX_BYTES:
        abort(413)
    sdp = payload.get("sdp")
    if sdp is not None:
        if not isinstance(sdp, str) or len(sdp) > SIGNAL_MAX_BYTES:
            abort(400)
        video_section = ""
        for section in sdp.split("m=")[1:]:
            if section.startswith("video "):
                video_section = section.split("\nm=", 1)[0]
                break
        if video_section:
            directions = [line for line in video_section.splitlines() if line in {
                "a=sendrecv", "a=sendonly", "a=recvonly", "a=inactive"
            }]
            direction = directions[-1] if directions else "a=sendrecv"
            if direction in {"a=sendrecv", "a=sendonly"} and not (room.allows_screen_sharing and sender.screen_share_allowed):
                abort(403)
    db.session.add(RoomSignal(
        room_id=room.id, sender_id=current_user.id, recipient_id=recipient_id,
        signal_type=signal_type, payload_json=payload,
    ))
    sender.last_seen_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify(ok=True)


@rooms_bp.get("/<int:room_id>/signals")
@login_required
def receive_signals(room_id):
    _room_or_404(room_id)
    _member_or_403(room_id)
    after = max(request.args.get("after", 0, type=int), 0)
    signals = RoomSignal.query.filter(
        RoomSignal.room_id == room_id, RoomSignal.recipient_id == current_user.id,
        RoomSignal.id > after,
    ).order_by(RoomSignal.id.asc()).limit(100).all()
    return jsonify(signals=[{
        "id": row.id, "sender_id": row.sender_id,
        "type": row.signal_type, "payload": row.payload_json,
    } for row in signals])


@rooms_bp.post("/<int:room_id>/quiz/answer")
@login_required
def answer_quiz(room_id):
    room = _room_or_404(room_id)
    _member_or_403(room.id)
    if room.room_type != "quiz":
        abort(404)
    question_id = request.form.get("question_id", type=int)
    question = RoomQuizQuestion.query.filter_by(id=question_id, room_id=room.id).first_or_404()
    existing = RoomQuizAnswer.query.filter_by(room_question_id=question.id, user_id=current_user.id).first()
    if existing:
        _say("You already answered this question.", "info")
        return redirect(url_for("rooms.detail", room_id=room.id))
    answer = request.form.get("answer", "")
    options = [_localized_option(option, room.language, current_user.explanation_lang) for option in question.options_json]
    if answer not in options:
        abort(400)
    correct_answer = _localized_option(question.correct_answer, room.language, current_user.explanation_lang)
    is_correct = answer == correct_answer
    db.session.add(RoomQuizAnswer(
        room_question_id=question.id, user_id=current_user.id,
        answer=answer, is_correct=is_correct,
    ))
    db.session.flush()
    total = RoomQuizQuestion.query.filter_by(room_id=room.id).count()
    answered = RoomQuizAnswer.query.join(RoomQuizQuestion).filter(
        RoomQuizQuestion.room_id == room.id, RoomQuizAnswer.user_id == current_user.id
    ).count()
    rewarded = False
    if total and answered >= total:
        rewarded = award_xp(current_user, "room_quiz", f"room-{room.id}", amount=15)
    db.session.commit()
    if rewarded:
        _say("Quiz complete. You earned 15 XP.", "success")
    else:
        _say("Correct answer." if is_correct else "Not quite. Keep practicing.", "success" if is_correct else "info")
    return redirect(url_for("rooms.detail", room_id=room.id))
