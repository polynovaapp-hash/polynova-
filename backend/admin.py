from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import case, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from backend import db
from models import (
    Comment, Language, Like, PlacementQuestion, Post, QuizQuestion, Room, RoomQuizBankQuestion,
    Unit, User, UserGoalInterest, UserLanguage, UserWord, Word,
)
from .localization import t

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")
LEARNING_CODES = ("zh", "ru", "it", "es", "ja")
QUESTION_MODELS = {
    "placement": ("Placement Test", "PlacementQuestion"),
    "unit": ("Unit Quiz", "QuizQuestion"),
    "room": ("Polynova Rooms Quiz", "RoomQuizBankQuestion"),
}


@admin_bp.before_request
def protect_admin():
    if not current_user.is_authenticated:
        return redirect(url_for("admin_auth.admin_login", next=request.full_path))
    from .access import is_allowed_admin
    if not is_allowed_admin(current_user):
        abort(403)


def _question_model(scope):
    try:
        label, model_name = QUESTION_MODELS[scope]
    except KeyError:
        abort(404)
    from models import PlacementQuestion
    return label, {"PlacementQuestion": PlacementQuestion, "QuizQuestion": QuizQuestion,
                   "RoomQuizBankQuestion": RoomQuizBankQuestion}[model_name]


def _question_data(scope, question):
    if scope == "unit":
        unit = question.unit
        return {"language_id": unit.language_id, "language": unit.language,
                "level": unit.level, "unit": unit}
    return {"language_id": question.language_id, "language": question.language,
            "level": question.level, "unit": None}


@admin_bp.get("/")
def index():
    return render_template("admin.html", stats={
        "users": User.query.count(), "languages": Language.query.count(),
        "units": Unit.query.count(), "words": Word.query.count(),
        "quizzes": PlacementQuestion.query.count() + QuizQuestion.query.count() + RoomQuizBankQuestion.query.count(),
        "posts": Post.query.count(), "rooms": Room.query.filter_by(is_active=True).count(),
    }, posts=Post.query.options(joinedload(Post.user)).order_by(Post.created_at.desc()).limit(8).all(),
       comments=Comment.query.options(joinedload(Comment.user)).order_by(Comment.created_at.desc()).limit(8).all(),
       rooms=Room.query.options(joinedload(Room.host), joinedload(Room.language)).filter_by(is_active=True).order_by(Room.created_at.desc()).limit(8).all())


@admin_bp.get("/users")
def users():
    query = User.query
    search = request.args.get("q", "").strip()
    language_code = request.args.get("language", "").strip()
    verification = request.args.get("verification", "").strip()
    if search:
        like = f"%{search}%"
        query = query.filter(or_(User.username.ilike(like), User.email.ilike(like)))
    if language_code in LEARNING_CODES:
        query = query.join(UserLanguage).join(Language).filter(Language.code == language_code).distinct()
    if verification == "verified":
        query = query.filter(User.is_verified.is_(True))
    elif verification == "pending":
        query = query.filter(User.is_verified.is_(False))
    page = query.order_by(User.created_at.desc(), User.id.desc()).paginate(
        page=request.args.get("page", 1, type=int), per_page=50, error_out=False)
    ids = [user.id for user in page.items]
    language_rows = UserLanguage.query.options(joinedload(UserLanguage.language)).filter(UserLanguage.user_id.in_(ids or [-1])).all()
    interest_rows = UserGoalInterest.query.join(UserLanguage).filter(UserLanguage.user_id.in_(ids or [-1])).all()
    word_counts = db.session.query(UserWord.user_id, func.count(UserWord.id),
                                   func.sum(case((UserWord.status == "Mastered", 1), else_=0))) \
        .filter(UserWord.user_id.in_(ids or [-1])).group_by(UserWord.user_id).all()
    details = {user_id: {"languages": [], "goals": [], "words": 0, "mastered": 0} for user_id in ids}
    link_ids = {}
    for link in language_rows:
        details[link.user_id]["languages"].append(f"{link.language.flag_emoji} {link.language.name} · {link.current_level}")
        if link.is_active:
            details[link.user_id]["goals"].append(link.primary_goal or "—")
        link_ids[link.id] = link.user_id
    for interest in interest_rows:
        if interest.user_language_id in link_ids:
            details[link_ids[interest.user_language_id]]["goals"].append(interest.goal)
    for user_id, total, mastered in word_counts:
        details[user_id]["words"] = int(total or 0)
        details[user_id]["mastered"] = int(mastered or 0)
    return render_template("admin_users.html", page=page, details=details,
                           languages=Language.query.filter(Language.code.in_(LEARNING_CODES)).order_by(Language.name).all(),
                           search=search, selected_language=language_code, verification=verification)


@admin_bp.post("/users/<int:user_id>/admin")
def toggle_admin(user_id):
    target = db.session.get(User, user_id)
    if target is None:
        abort(404)
    if target.id == current_user.id:
        flash(t("You cannot change your own admin access here."), "error")
    elif target.is_admin and User.query.filter_by(is_admin=True).count() <= 1:
        flash(t("At least one administrator must remain."), "error")
    else:
        target.is_admin = not target.is_admin
        db.session.commit()
        flash(t("Administrator status updated."), "success")
    return redirect(request.referrer or url_for("admin.users"))


def _question_list(scope):
    label, model = _question_model(scope)
    language_code = request.args.get("language", "").strip()
    level = request.args.get("level", "").strip()
    unit_id = request.args.get("unit", type=int)
    search = request.args.get("q", "").strip()
    if scope == "unit":
        query = model.query.join(Unit).options(joinedload(model.unit).joinedload(Unit.language))
        if language_code in LEARNING_CODES:
            query = query.filter(Unit.language.has(Language.code == language_code))
        if level in LEVELS:
            query = query.filter(Unit.level == level)
        if unit_id:
            query = query.filter(model.unit_id == unit_id)
    else:
        query = model.query.options(joinedload(model.language))
        if language_code in LEARNING_CODES:
            query = query.join(Language).filter(Language.code == language_code)
        if level in LEVELS:
            query = query.filter(model.level == level)
    if search:
        query = query.filter(model.question_text.ilike(f"%{search}%"))
    page = query.order_by(model.id.desc()).paginate(page=request.args.get("page", 1, type=int), per_page=50, error_out=False)
    rows = [{"record": item, **_question_data(scope, item)} for item in page.items]
    return label, page, rows


@admin_bp.get("/questions")
def questions():
    scope = request.args.get("scope", "placement")
    label, page, rows = _question_list(scope)
    return render_template("admin_questions.html", scope=scope, scope_label=label,
                           page=page, rows=rows, levels=LEVELS,
                           languages=Language.query.filter(Language.code.in_(LEARNING_CODES)).order_by(Language.name).all(),
                           units=Unit.query.options(joinedload(Unit.language)).order_by(Unit.language_id, Unit.level, Unit.order_index).all(),
                           search=request.args.get("q", ""), selected_language=request.args.get("language", ""),
                           selected_level=request.args.get("level", ""), selected_unit=request.args.get("unit", ""))


def _question_form(scope, question=None):
    label, model = _question_model(scope)
    if request.method == "POST":
        question_text = request.form.get("question_text", "").strip()
        options = list(dict.fromkeys(line.strip() for line in request.form.get("options", "").splitlines() if line.strip()))
        correct = request.form.get("correct_answer", "").strip()
        explanation_en = request.form.get("explanation_en", "").strip() or None
        explanation_tr = request.form.get("explanation_tr", "").strip() or None
        explanation_az = request.form.get("explanation_az", "").strip() or None
        if not question_text or len(question_text) > 2000 or not 2 <= len(options) <= 4 or correct not in options:
            flash(t("Enter a question, two to four options, and the exact correct answer."), "error")
        else:
            if scope == "unit":
                unit = db.session.get(Unit, request.form.get("unit_id", type=int))
                if unit is None:
                    flash(t("Choose a valid unit for this quiz question."), "error")
                    unit_id = None
                else:
                    unit_id = unit.id
            else:
                language = Language.query.filter(Language.id == request.form.get("language_id", type=int),
                                                 Language.code.in_(LEARNING_CODES)).first()
                level = request.form.get("level", "")
                if language is None or level not in LEVELS:
                    flash(t("Choose a supported learning language and level."), "error")
                    unit_id = None
                else:
                    unit_id = None
            if scope == "unit" and unit_id is None:
                pass
            elif scope != "unit" and (language is None or level not in LEVELS):
                pass
            else:
                if question is None:
                    question = model()
                    db.session.add(question)
                if scope == "unit":
                    question.unit_id = unit_id
                else:
                    question.language_id = language.id
                    question.level = level
                question.question_text = question_text
                question.options_json = options
                question.correct_answer = correct
                question.explanation_en = explanation_en
                question.explanation_tr = explanation_tr
                question.explanation_az = explanation_az
                try:
                    db.session.commit()
                except IntegrityError:
                    db.session.rollback()
                    flash(t("A question with this text already exists for the selected level."), "error")
                else:
                    flash(t("Question saved."), "success")
                    return redirect(url_for("admin.questions", scope=scope))
    values = {
        "scope": scope, "scope_label": label,
        "languages": Language.query.filter(Language.code.in_(LEARNING_CODES)).order_by(Language.name).all(),
        "units": Unit.query.options(joinedload(Unit.language)).order_by(Unit.language_id, Unit.level, Unit.order_index).all(),
        "levels": LEVELS, "question": question,
        "question_data": _question_data(scope, question) if question else {},
        "options_text": "\n".join(question.options_json or []) if question else "",
    }
    return render_template("admin_question_form.html", **values)


@admin_bp.route("/questions/new", methods=["GET", "POST"])
def new_question():
    scope = request.values.get("scope", "placement")
    _question_model(scope)
    return _question_form(scope)


@admin_bp.route("/questions/<scope>/<int:question_id>/edit", methods=["GET", "POST"])
def edit_question(scope, question_id):
    _, model = _question_model(scope)
    question = db.session.get(model, question_id)
    if question is None:
        abort(404)
    return _question_form(scope, question)


@admin_bp.post("/questions/<scope>/<int:question_id>/delete")
def delete_question(scope, question_id):
    _, model = _question_model(scope)
    question = db.session.get(model, question_id)
    if question is None:
        abort(404)
    db.session.delete(question)
    db.session.commit()
    flash(t("Question deleted."), "success")
    return redirect(url_for("admin.questions", scope=scope))


@admin_bp.post("/content/word")
def create_word():
    term = request.form.get("term", "").strip()
    language = db.session.get(Language, request.form.get("language_id", type=int))
    unit = db.session.get(Unit, request.form.get("unit_id", type=int))
    translation_en = request.form.get("translation_en", "").strip()
    translation_tr = request.form.get("translation_tr", "").strip()
    if not term or not language or not unit or unit.language_id != language.id or not translation_en or not translation_tr:
        flash(t("Check the required word fields and matching language/unit."), "error")
        return redirect(url_for("admin.index"))
    db.session.add(Word(language_id=language.id, unit_id=unit.id, term=term,
                        phonetic=request.form.get("phonetic", "").strip() or None,
                        translation_en=translation_en, translation_tr=translation_tr,
                        translation_az=request.form.get("translation_az", "").strip() or None,
                        example_sentence=request.form.get("example_sentence", "").strip() or None,
                        example_en=request.form.get("example_en", "").strip() or None,
                        example_tr=request.form.get("example_tr", "").strip() or None,
                        example_az=request.form.get("example_az", "").strip() or None))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash(t("Could not save the word. Check for a duplicate in this unit."), "error")
    else:
        flash(t("Word added."), "success")
    return redirect(url_for("admin.index"))


@admin_bp.post("/content/unit")
def create_unit():
    language = db.session.get(Language, request.form.get("language_id", type=int))
    title = request.form.get("title", "").strip()
    level = request.form.get("level", "A1")
    goal = request.form.get("goal_category", "").strip()
    order = request.form.get("order_index", type=int)
    if not language or not title or not goal or level not in LEVELS or not order or order < 1:
        flash(t("Check the required unit fields."), "error")
    else:
        db.session.add(Unit(language_id=language.id, title=title, level=level,
                            goal_category=goal, order_index=order,
                            description=request.form.get("description", "").strip() or None))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash(t("Could not save the unit. That sequence may already exist."), "error")
        else:
            flash(t("Unit added."), "success")
    return redirect(url_for("admin.index"))


@admin_bp.post("/content/quiz")
def create_quiz():
    return _question_form("unit")


@admin_bp.post("/posts/<int:post_id>/delete")
def delete_post(post_id):
    post = db.session.get(Post, post_id)
    if post is None:
        abort(404)
    db.session.delete(post)
    db.session.commit()
    flash(t("Post removed."), "success")
    return redirect(url_for("admin.index"))


@admin_bp.post("/comments/<int:comment_id>/delete")
def delete_comment(comment_id):
    comment = db.session.get(Comment, comment_id)
    if comment is None:
        abort(404)
    db.session.delete(comment)
    db.session.commit()
    flash(t("Comment removed."), "success")
    return redirect(url_for("admin.index"))


@admin_bp.post("/rooms/<int:room_id>/close")
def close_room(room_id):
    room = db.session.get(Room, room_id)
    if room is None:
        abort(404)
    room.is_active = False
    db.session.commit()
    flash(t("Room closed."), "success")
    return redirect(url_for("admin.index"))
