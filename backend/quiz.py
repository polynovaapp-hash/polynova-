import math
from datetime import datetime,timezone
from flask import Blueprint,abort,flash,redirect,render_template,request,session,url_for
from flask_login import current_user,login_required
from backend import db
from models import QuizQuestion,QuizResult,UserProgress,UserWord,Word
from .learning_path import get_accessible_unit,get_active_path
from .word_review import shown_translation,update_word
from .xp import award_xp
from .localization import translate_option,localized_explanation,t

quiz_bp=Blueprint("quizzes",__name__,url_prefix="/quiz")

def build_items(unit,user):
    questions=QuizQuestion.query.filter_by(unit_id=unit.id).order_by(QuizQuestion.id).all()
    all_words=Word.query.filter_by(language_id=unit.language_id).all()
    unit_words=Word.query.filter_by(unit_id=unit.id).all()
    items=[]
    for q in questions:
        word=next((w for w in unit_words if w.term and w.term in q.question_text),None)
        options=[translate_option(option,user.explanation_lang,all_words) for option in q.options_json]
        answer=translate_option(q.correct_answer,user.explanation_lang,all_words)
        prompt=t("What does {term} mean?",user.explanation_lang).format(term=word.term) if word else q.question_text
        items.append({"kind":"quiz","id":q.id,"text":prompt,"options":options,"answer":answer,"explanation":localized_explanation(q,user.explanation_lang),"model":q})
    review=UserWord.query.join(Word).filter(UserWord.user_id==user.id,Word.language_id==unit.language_id,UserWord.status=="Needs Review").order_by(UserWord.wrong_count.desc(),UserWord.next_review_at.asc().nullsfirst()).limit(3).all()
    all_words=Word.query.filter_by(language_id=unit.language_id).all()
    for item in review:
        choices=[shown_translation(item.word,user.explanation_lang)]
        choices.extend(shown_translation(word,user.explanation_lang) for word in all_words if word.id!=item.word_id)
        items.append({"kind":"review","id":item.id,"text":t("What does {term} mean?",user.explanation_lang).format(term=item.word.term),"options":list(dict.fromkeys(choices))[:4],"answer":shown_translation(item.word,user.explanation_lang),"model":item})
    return items

def matched_word(unit,question):
    for word in Word.query.filter_by(unit_id=unit.id).all():
        if word.term and word.term in question.question_text:return word
    return None

@quiz_bp.route("/unit/<int:unit_id>",methods=["GET","POST"])
@login_required
def unit_quiz(unit_id):
    row,unit,progress,allowed=get_accessible_unit(current_user.id,unit_id)
    if not allowed:
        flash(t("This unit is locked until you pass the previous unit quiz.",current_user.explanation_lang),"info")
        return redirect(url_for("learning.path_page"))
    items=build_items(unit,current_user)
    result=session.pop("last_quiz_result",None)
    if request.method=="POST":
        wrong=[];score=0
        for item in items:
            answer=request.form.get(("rw_" if item["kind"]=="review" else "q_")+str(item["id"]),"").strip()
            correct=answer.casefold()==str(item["answer"]).strip().casefold()
            if correct:
                score+=1
                if item["kind"]=="review":update_word(current_user,item["model"].word,True)
                source=f"quiz-{unit.id}-review-word-{item['model'].word_id}" if item["kind"]=="review" else f"quiz-{unit.id}-question-{item['id']}"
                award_xp(current_user,"task",source)
            elif item["kind"]=="review":
                update_word(current_user,item["model"].word,False);wrong.append({"question":item["text"],"answer":item["answer"],"explanation":None})
            else:
                word=matched_word(unit,item["model"])
                if word:update_word(current_user,word,False);wrong.append({"question":item["text"],"answer":item["answer"],"explanation":item.get("explanation")})
                else:wrong.append({"question":item["text"],"answer":item["answer"],"explanation":item.get("explanation")})
        total=len(items);passed=bool(total and score>=math.ceil(total*.8))
        db.session.add(QuizResult(user_id=current_user.id,unit_id=unit.id,score=score,total_questions=total))
        first_pass=passed and not progress.is_completed
        if passed:
            progress.is_completed=True;progress.completed_at=progress.completed_at or datetime.now(timezone.utc)
            if first_pass:award_xp(current_user,"unit_quiz",unit.id)
            path_row,states=get_active_path(current_user.id)
            for index,(candidate,candidate_progress) in enumerate(states):
                if candidate.id==unit.id and index+1<len(states):
                    states[index+1][1].is_unlocked=True
                    break
            flash(t("Unit quiz passed. The next unit is unlocked.",current_user.explanation_lang),"success")
        else:
            flash(t("Not passed yet. No lives are lost; review the answers and try again.",current_user.explanation_lang),"info")
        db.session.commit()
        session["last_quiz_result"]={"score":score,"total":total,"passed":passed,"wrong":wrong}
        return redirect(url_for("quizzes.unit_quiz",unit_id=unit.id))
    return render_template("quiz.html",unit=unit,items=items,result=result,pass_percent=80)
