from datetime import datetime,timezone
from flask import Blueprint,abort,flash,redirect,render_template,request,url_for
from flask_login import current_user,login_required
from backend import db
from models import UserWord,Word
from .word_review import shown_translation,update_word
from .xp import award_xp
from .localization import t

unknown_bp=Blueprint("unknown",__name__,url_prefix="/unknown-words")
VALID_STATUSES=["New","Learning","Needs Review","Mastered"]

@unknown_bp.get("/")
@login_required
def index():
    status=request.args.get("status","")
    if status not in VALID_STATUSES and status!="due":status=""
    query=UserWord.query.filter_by(user_id=current_user.id).join(Word)
    if status in VALID_STATUSES:query=query.filter(UserWord.status==status)
    elif status=="due":query=query.filter((UserWord.next_review_at.is_(None)) | (UserWord.next_review_at<=datetime.now(timezone.utc)))
    items=query.order_by(UserWord.next_review_at.asc().nullsfirst(),UserWord.id.desc()).all()
    translations={}
    options={}
    for item in items:
        translations[item.id]=shown_translation(item.word,current_user.explanation_lang)
        pool=Word.query.filter_by(language_id=item.word.language_id).filter(Word.id!=item.word_id).limit(3).all()
        choices=[translations[item.id]]+[shown_translation(other,current_user.explanation_lang) for other in pool]
        options[item.id]=list(dict.fromkeys(choices))
    labels={item:t(item,current_user.explanation_lang) for item in VALID_STATUSES}
    return render_template("unknown_words.html",items=items,translations=translations,options=options,status=status,statuses=VALID_STATUSES,status_labels=labels)

@unknown_bp.post("/review/<int:user_word_id>")
@login_required
def review(user_word_id):
    item=UserWord.query.filter_by(id=user_word_id,user_id=current_user.id).first_or_404()
    answer=request.form.get("answer","").strip().casefold()
    correct=answer==shown_translation(item.word,current_user.explanation_lang).strip().casefold()
    update_word(current_user,item.word,correct)
    if correct:
        award_xp(current_user,"task",f"unknown-review-word-{item.word_id}")
        flash(t("Correct. The word stays in your review history and its next interval is longer.",current_user.explanation_lang),"success")
    else:flash(t("Review again soon: {meaning}",current_user.explanation_lang).format(meaning=shown_translation(item.word,current_user.explanation_lang)),"info")
    db.session.commit()
    return redirect(url_for("unknown.index",status=request.args.get("status","")))
