from datetime import datetime,timezone
from flask import Blueprint,abort,flash,redirect,render_template,request,url_for
from flask_login import current_user,login_required
from backend import db
from models import Lesson,LessonProgress,UserWord,Word
from .learning_path import get_accessible_unit
from .xp import award_xp

lessons_bp=Blueprint("lessons",__name__,url_prefix="/lessons")
from .word_review import update_word,shown_translation,shown_example
from .localization import t

@lessons_bp.get("/unit/<int:unit_id>")
@login_required
def unit_lesson(unit_id):
    row,unit,progress,allowed=get_accessible_unit(current_user.id,unit_id)
    if not allowed:flash(t("This unit is locked until the previous quiz is passed.",current_user.explanation_lang),"info");return redirect(url_for("learning.path_page"))
    lessons=Lesson.query.filter_by(unit_id=unit.id).order_by(Lesson.id).all()
    words=Word.query.filter_by(unit_id=unit.id).order_by(Word.id).all()
    completion={item.lesson_id:item.is_completed for item in LessonProgress.query.filter_by(user_id=current_user.id).filter(LessonProgress.lesson_id.in_([lesson.id for lesson in lessons] or [-1])).all()}
    statuses={item.word_id:item.status for item in UserWord.query.filter_by(user_id=current_user.id).filter(UserWord.word_id.in_([word.id for word in words] or [-1])).all()}
    choices={word.id:list(dict.fromkeys([shown_translation(word,current_user.explanation_lang)]+[shown_translation(other,current_user.explanation_lang) for other in words if other.id!=word.id][:3])) for word in words}
    examples={word.id:shown_example(word,current_user.explanation_lang) for word in words}
    return render_template("lesson.html",row=row,unit=unit,lessons=lessons,words=words,completion=completion,statuses=statuses,choices=choices,examples=examples,explanation_lang=current_user.explanation_lang)

@lessons_bp.post("/unit/<int:unit_id>/practice")
@login_required
def practice(unit_id):
    row,unit,progress,allowed=get_accessible_unit(current_user.id,unit_id)
    if not allowed:abort(403)
    word=Word.query.filter_by(id=request.form.get("word_id",type=int),unit_id=unit.id).first_or_404()
    guess=request.form.get("answer","").strip().casefold()
    correct=(request.form.get("mark_unknown")!="1" and guess==shown_translation(word,current_user.explanation_lang).strip().casefold())
    update_word(current_user,word,correct)
    if correct:
        award_xp(current_user,"task",f"lesson-{unit.id}-word-{word.id}")
        flash(t("Correct — your review interval has been updated.",current_user.explanation_lang),"success")
    else:
        flash(t("Added to Unknown Words. Correct meaning: {meaning}",current_user.explanation_lang).format(meaning=shown_translation(word,current_user.explanation_lang)),"info")
    db.session.commit()
    return redirect(url_for("lessons.unit_lesson",unit_id=unit.id))

@lessons_bp.post("/unit/<int:unit_id>/step/<int:lesson_id>/complete")
@login_required
def complete_step(unit_id,lesson_id):
    row,unit,progress,allowed=get_accessible_unit(current_user.id,unit_id)
    if not allowed:abort(403)
    lesson=Lesson.query.filter_by(id=lesson_id,unit_id=unit.id).first_or_404()
    done=LessonProgress.query.filter_by(user_id=current_user.id,lesson_id=lesson.id).first()
    if not done:
        done=LessonProgress(user_id=current_user.id,lesson_id=lesson.id,is_completed=True,completed_at=datetime.now(timezone.utc));db.session.add(done)
    else:done.is_completed=True;done.completed_at=done.completed_at or datetime.now(timezone.utc)
    db.session.commit();flash(t("Lesson step saved.",current_user.explanation_lang),"success")
    return redirect(url_for("lessons.unit_lesson",unit_id=unit.id, _anchor=lesson.step_type))
