from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required
from backend import db
from models import Language, PlacementQuestion, PlacementResult, UserLanguage
from .localization import translate_option, localized_explanation, t

placement_bp=Blueprint("placement",__name__,url_prefix="/onboarding")
LEVELS=["A1","A2","B1","B2","C1","C2"]
GOALS={"Travel":"Travel","Education":"Education","Work":"Work","Daily Life":"Daily Life","Social Communication":"Social Communication","Business":"Business","Other":"Other"}
GOAL_LABELS={"Travel":{"en":"Travel","tr":"Seyahat","az":"Səyahət"},"Education":{"en":"Education","tr":"Eğitim","az":"Təhsil"},"Work":{"en":"Work and career","tr":"İş ve kariyer","az":"İş və karyera"},"Daily Life":{"en":"Daily life","tr":"Günlük yaşam","az":"Gündəlik həyat"},"Social Communication":{"en":"Social communication","tr":"Sosyal iletişim","az":"Sosial ünsiyyət"},"Business":{"en":"Business","tr":"İş dünyası","az":"Biznes"},"Other":{"en":"Other interests","tr":"Diğer ilgi alanları","az":"Digər maraqlar"}}
def active_language():
    return UserLanguage.query.filter_by(user_id=current_user.id,is_active=True).first()
def select_question(user_language_id,language_id,level,seen):
    from models import Word
    lang=current_user.explanation_lang
    words=Word.query.filter_by(language_id=language_id).all()
    def localize(record, text, options, answer, qlevel, qid):
        localized_options=[translate_option(option,lang,words) for option in options]
        localized_answer=translate_option(answer,lang,words)
        return {"id":qid,"text":text,"options":localized_options,"answer":localized_answer,"explanation":localized_explanation(record,lang) if record else None,"level":qlevel}
    candidates=PlacementQuestion.query.filter_by(language_id=language_id,level=level).all()
    available=[q for q in candidates if q.id not in seen]
    if available:
        q=available[0];return localize(q,q.question_text,q.options_json,q.correct_answer,level,q.id)
    nearby=PlacementQuestion.query.filter(PlacementQuestion.language_id==language_id,PlacementQuestion.id.notin_(seen or [-1])).all()
    nearby.sort(key=lambda q:abs(LEVELS.index(q.level)-LEVELS.index(level)) if q.level in LEVELS else 10)
    if nearby:
        q=nearby[0];return localize(q,q.question_text,q.options_json,q.correct_answer,q.level,q.id)
    return None
@placement_bp.get("/languages")
@login_required
def languages():
    return render_template("languages.html",languages=Language.query.filter(Language.code.in_(["zh","ru","it","es","ja"])).order_by(Language.name).all())
@placement_bp.post("/languages")
@login_required
def choose_language():
    language=Language.query.filter(Language.code.in_(["zh","ru","it","es","ja"]),Language.code==request.form.get("language")).first_or_404()
    UserLanguage.query.filter_by(user_id=current_user.id).update({"is_active":False})
    row=UserLanguage.query.filter_by(user_id=current_user.id,language_id=language.id).first()
    if row is None: row=UserLanguage(user_id=current_user.id,language_id=language.id,current_level="A1",primary_goal="Travel"); db.session.add(row)
    row.is_active=True; db.session.commit()
    return redirect(url_for("placement.placement_start"))
@placement_bp.post("/explanation-language")
def set_explanation_language():
    code=request.form.get("explanation_lang") or request.form.get("lang")
    if code not in ("en","tr","az"): abort(400)
    session["explanation_lang"]=code; session["lang"]=code
    if current_user.is_authenticated:
        current_user.explanation_lang=code
        db.session.commit()
    flash({"en":"Explanation language updated.","tr":"Açıklama dili güncellendi.","az":"İzah dili yeniləndi."}[code],"success")
    return redirect(request.referrer or url_for("main.index"))
@placement_bp.route("/placement/start",methods=["GET","POST"])
@login_required
def placement_start():
    row=active_language()
    if not row:return redirect(url_for("placement.languages"))
    if request.method=="POST":
        session["placement"]={"user_language_id":row.id,"language_id":row.language_id,"level":"B1","start_level":"B1","seen":[],"score":0,"count":0}
        return redirect(url_for("placement.placement_question"))
    return render_template("placement.html",mode="intro",language=row.language.name,level_count=len(LEVELS))
@placement_bp.get("/placement/question")
@login_required
def placement_question():
    state=session.get("placement"); row=active_language()
    if not state or not row or row.id!=state.get("user_language_id"):return redirect(url_for("placement.placement_start"))
    if state["count"]>=6:return finish_placement(state,row)
    q=select_question(row.id,row.language_id,state["level"],state["seen"])
    if q is None:
        if state["count"]:
            return finish_placement(state,row)
        return render_template("placement.html",mode="empty",language=row.language.name)
    state["current"]=q; feedback=state.pop("feedback",None); session["placement"]=state
    return render_template("placement.html",mode="question",question=q,number=state["count"]+1,total=6,level=state["level"],lang=row.language.name,feedback=feedback)

@placement_bp.post("/placement/skip")
@login_required
def skip_placement():
    state=session.get("placement"); row=active_language()
    if not state or not row or row.id!=state.get("user_language_id"):
        return redirect(url_for("placement.placement_start"))
    state["count"]=0
    state["score"]=0
    flash(t("No placement questions are available yet. You can continue and adjust your level later.",current_user.explanation_lang),"info")
    return finish_placement(state,row)
@placement_bp.post("/placement/answer")
@login_required
def placement_answer():
    state=session.get("placement"); row=active_language()
    if not state or not row or row.id!=state.get("user_language_id") or not state.get("current"):return redirect(url_for("placement.placement_start"))
    q=state["current"]; answer=request.form.get("answer","")
    state["seen"].append(q["id"])
    correct=answer==q["answer"]
    explanation=q.get("explanation")
    if not explanation: explanation=(t("Correct",current_user.explanation_lang)+"." if correct else t("Correct answer:",current_user.explanation_lang)+f" {q['answer']}.")
    state["feedback"]={"correct":correct,"explanation":explanation}
    if correct:state["score"]+=1;state["level"]=LEVELS[min(LEVELS.index(state["level"])+1,len(LEVELS)-1)]
    else:state["level"]=LEVELS[max(LEVELS.index(state["level"])-1,0)]
    state["count"]+=1;state.pop("current",None);session["placement"]=state
    return redirect(url_for("placement.placement_question"))
def finish_placement(state,row):
    row.current_level=state["level"]
    db.session.add(PlacementResult(user_id=current_user.id,user_language_id=row.id,starting_level=state["start_level"],final_level=state["level"],score=state["score"],question_count=state["count"]))
    db.session.commit();session.pop("placement",None)
    return redirect(url_for("placement.goals"))
@placement_bp.route("/goals",methods=["GET","POST"])
@login_required
def goals():
    from models import UserGoalInterest
    row=active_language()
    if not row:return redirect(url_for("placement.languages"))
    if request.method=="POST":
        primary=request.form.get("primary_goal")
        if primary not in GOALS:abort(400)
        extras=sorted({g for g in request.form.getlist("additional_goals") if g in GOALS and g!=primary})
        row.primary_goal=primary
        UserGoalInterest.query.filter_by(user_language_id=row.id).delete()
        db.session.add_all([UserGoalInterest(user_language_id=row.id,goal=g) for g in extras])
        db.session.flush()
        from models import Unit, UserProgress
        from .learning_path import ensure_scaffold
        for previous in UserProgress.query.join(Unit).filter(UserProgress.user_id==current_user.id,Unit.language_id==row.language_id).all():
            previous.is_unlocked=False
        units=ensure_scaffold(row)
        for index,unit in enumerate(units):
            progress=UserProgress.query.filter_by(user_id=current_user.id,unit_id=unit.id).first()
            if not progress:db.session.add(UserProgress(user_id=current_user.id,unit_id=unit.id,is_unlocked=index==0))
            else:progress.is_unlocked=(index==0)
        db.session.commit()
        return redirect(url_for("placement.summary"))
    selected=[g.goal for g in UserGoalInterest.query.filter_by(user_language_id=row.id).all()]
    return render_template("goals.html",goals=list(GOALS),labels={key:value.get(current_user.explanation_lang,value["en"]) for key,value in GOAL_LABELS.items()},primary=row.primary_goal or "",selected=selected,lang=row.language.name,level=row.current_level)
@placement_bp.get("/summary")
@login_required
def summary():
    row=active_language()
    if not row:return redirect(url_for("placement.languages"))
    return render_template("onboarding_complete.html",row=row)
