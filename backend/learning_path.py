from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required
from backend import db
from models import Language, UserLanguage, Unit, Lesson, Word, QuizQuestion, UserProgress
from .localization import t

learning_bp=Blueprint("learning",__name__,url_prefix="/learning")
STEPS=[("vocabulary","Vocabulary"),("pronunciation","Pronunciation"),("grammar","Grammar"),("sentence_building","Sentence building"),("dialogue","Dialogue")]
SAMPLES={
 "zh":[("你好","nǐ hǎo","hello","merhaba"),("谢谢","xièxie","thank you","teşekkürler"),("请","qǐng","please","lütfen")],
 "ru":[("Привет","privet","hello","merhaba"),("Спасибо","spasibo","thank you","teşekkürler"),("Пожалуйста","pozhaluysta","please","lütfen")],
 "it":[("Ciao","chao","hello","merhaba"),("Grazie","gratsye","thank you","teşekkürler"),("Per favore","per favore","please","lütfen")],
 "es":[("Hola","ola","hello","merhaba"),("Gracias","grasias","thank you","teşekkürler"),("Por favor","por favor","please","lütfen")],
 "ja":[("こんにちは","konnichiwa","hello","merhaba"),("ありがとう","arigatou","thank you","teşekkürler"),("お願いします","onegaishimasu","please","lütfen")]
}
SAMPLES_AZ={"你好":"salam","谢谢":"təşəkkür edirəm","请":"zəhmət olmasa","Привет":"salam","Спасибо":"təşəkkür edirəm","Пожалуйста":"zəhmət olmasa","Ciao":"salam","Grazie":"təşəkkür edirəm","Per favore":"zəhmət olmasa","Hola":"salam","Gracias":"təşəkkür edirəm","Por favor":"zəhmət olmasa","こんにちは":"salam","ありがとう":"təşəkkür edirəm","お願いします":"zəhmət olmasa"}
GOAL_TITLES={"Travel":["Travel essentials","Getting around","Real-world practice"],"Education":["Learning basics","Study routine","Academic practice"],"Work":["Workplace basics","Working together","Professional practice"],"Daily Life":["Everyday essentials","Daily conversations","Practical practice"],"Social Communication":["Meeting people","Keep the conversation going","Social practice"],"Business":["Business basics","Working with clients","Business practice"],"Other":["Getting started","Build your skills","Practice and review"]}

def active_language(user_id):
    return UserLanguage.query.filter_by(user_id=user_id,is_active=True).first()

def ensure_scaffold(row):
    language=row.language;goal=row.primary_goal or "Travel";vocab=SAMPLES.get(language.code,SAMPLES["zh"])
    titles=GOAL_TITLES.get(goal,GOAL_TITLES["Other"])
    existing=Unit.query.filter_by(language_id=row.language_id,level=row.current_level,goal_category=goal).order_by(Unit.order_index).all()
    next_order=max([unit.order_index for unit in existing],default=0)+1
    existing_count=len(existing)
    for offset in range(max(0,3-existing_count)):
        unit=Unit(language_id=row.language_id,level=row.current_level,goal_category=goal,order_index=next_order+offset,title=titles[(existing_count+offset)%len(titles)],description=f"{goal} practice for {language.name} learners at {row.current_level}.")
        db.session.add(unit);db.session.flush();existing.append(unit)
    for unit in existing:
        words=Word.query.filter_by(unit_id=unit.id).all()
        if not words:
            for term,phonetic,en,tr in vocab:
                word=Word(language_id=row.language_id,unit_id=unit.id,term=term,phonetic=phonetic,translation_en=en,translation_tr=tr,translation_az=SAMPLES_AZ.get(term),example_sentence=term,example_en=en,example_tr=tr,example_az=SAMPLES_AZ.get(term))
                db.session.add(word);words.append(word)
            db.session.flush()
        present={lesson.step_type for lesson in Lesson.query.filter_by(unit_id=unit.id).all()}
        for step,title in STEPS:
            if step not in present:db.session.add(Lesson(unit_id=unit.id,step_type=step,title=title,content_json={"goal":goal,"level":row.current_level}))
    db.session.flush()
    return Unit.query.filter_by(language_id=row.language_id,level=row.current_level,goal_category=goal).order_by(Unit.order_index,Unit.id).all()

def get_active_path(user_id, create=True):
    row=active_language(user_id)
    if not row:return None,[]
    units=Unit.query.filter_by(language_id=row.language_id,level=row.current_level,goal_category=row.primary_goal or "Travel").order_by(Unit.order_index,Unit.id).all()
    if len(units)<3 and create:units=ensure_scaffold(row)
    previous_completed=True
    states=[]
    for unit in units:
        progress=UserProgress.query.filter_by(user_id=user_id,unit_id=unit.id).first()
        if not progress:
            progress=UserProgress(user_id=user_id,unit_id=unit.id,is_unlocked=previous_completed)
            db.session.add(progress);db.session.flush()
        else:
            progress.is_unlocked=bool(progress.is_completed or previous_completed)
        states.append((unit,progress))
        previous_completed=bool(progress.is_completed)
    db.session.commit()
    return row,states

def get_accessible_unit(user_id,unit_id):
    row,states=get_active_path(user_id)
    for unit,progress in states:
        if unit.id==unit_id:
            if not progress.is_unlocked and not progress.is_completed:
                return row,unit,progress,False
            return row,unit,progress,True
    return row,None,None,False

@learning_bp.get("/path")
@login_required
def path_page():
    row,states=get_active_path(current_user.id)
    if not row:return redirect(url_for("placement.languages"))
    return render_template("learning_path.html",row=row,states=states)

@learning_bp.get("/unit/<int:unit_id>")
@login_required
def open_unit(unit_id):
    row,unit,progress,allowed=get_accessible_unit(current_user.id,unit_id)
    if not allowed:
        flash(t("This unit is locked until you pass the previous unit quiz."),"info")
        return redirect(url_for("learning.path_page"))
    return redirect(url_for("lessons.unit_lesson",unit_id=unit_id))
