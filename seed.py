"""Idempotently seed Polynova's language catalog and Chinese B1 travel prototype."""
import json
from pathlib import Path

from sqlalchemy import text

from backend import create_app, db
from models import Language, PlacementQuestion, Unit, Word, Lesson

LANGUAGES=[("zh","Chinese","🇨🇳"),("ru","Russian","🇷🇺"),("it","Italian","🇮🇹"),("es","Spanish","🇪🇸"),("ja","Japanese / 日本語","🇯🇵")]
UNITS=[
("Vocabulary Review","Review essential travel vocabulary.",[("机场","jīchǎng","airport","havaalanı","我在机场等你。","I am waiting for you at the airport.","Seni havaalanında bekliyorum."),("护照","hùzhào","passport","pasaport","请带上护照。","Please bring your passport.","Lütfen pasaportunu getir.")]),
("At the Airport","Ask for help and navigate the airport.",[("登机口","dēngjīkǒu","boarding gate","biniş kapısı","登机口在前面。","The boarding gate is ahead.","Biniş kapısı ileride."),("行李","xíngli","luggage","bagaj","我的行李很重。","My luggage is heavy.","Bagajım çok ağır.")]),
("Hotel Reservation","Book a room and handle check-in.",[("预订","yùdìng","to reserve","rezervasyon yapmak","我想预订一个房间。","I would like to reserve a room.","Bir oda ayırtmak istiyorum."),("房间","fángjiān","room","oda","房间有窗户吗？","Does the room have a window?","Odada pencere var mı?")]),
("Restaurants","Order food and ask about a menu.",[("菜单","càidān","menu","menü","请给我菜单。","Please give me the menu.","Lütfen menüyü verir misiniz?"),("好吃","hǎochī","delicious","lezzetli","这个菜很好吃。","This dish is delicious.","Bu yemek çok lezzetli.")])
]
def ensure(model, filters, values):
    row=model.query.filter_by(**filters).first()
    if row is None: row=model(**values); db.session.add(row)
    else:
        for key,value in values.items():
            if getattr(row,key,None) in (None,""):
                setattr(row,key,value)
    return row
def seed_catalog():
    # A committed marker preserves administrator edits across worker reloads.
    db.session.execute(text("CREATE TABLE IF NOT EXISTS catalog_seeds (name VARCHAR(80) PRIMARY KEY)"))
    result = db.session.execute(text("INSERT OR IGNORE INTO catalog_seeds (name) VALUES ('initial-placement-v1')"))
    if not result.rowcount:
        db.session.commit()
        return
    for code,name,flag in LANGUAGES: ensure(Language,{"code":code},{"code":code,"name":name,"flag_emoji":flag})
    db.session.flush()
    zh=Language.query.filter_by(code="zh").one()
    questions = json.loads((Path(__file__).resolve().parent / "data" / "placement_questions.json").read_text(encoding="utf8"))
    languages = {language.code: language for language in Language.query.all()}
    for question in questions:
        key = dict(language_id=languages[question["language"]].id, level=question["level"],
                   question_text=question["prompt_en"])
        if not PlacementQuestion.query.filter_by(**key).first():
            db.session.add(PlacementQuestion(**key, options_json=question["options_en"],
                correct_answer=question["correct_en"], explanation_en=question["exp_en"],
                explanation_tr=question["exp_tr"], explanation_az=question["exp_az"]))
    for idx,(title,description,words) in enumerate(UNITS,1):
        unit=ensure(Unit,{"language_id":zh.id,"level":"B1","goal_category":"Travel","order_index":idx},{"language_id":zh.id,"level":"B1","goal_category":"Travel","order_index":idx,"title":title,"description":description})
        db.session.flush()
        for term,pinyin,en,tr,example,example_en,example_tr in words:
            az_terms={"机场":"hava limanı","护照":"pasport","登机口":"minik qapısı","行李":"baqaj","预订":"bron etmək","房间":"otaq","菜单":"menyu","好吃":"dadlı"}
            az_examples={"机场":"Mən hava limanında səni gözləyirəm.","护照":"Zəhmət olmasa pasportunu gətir.","登机口":"Minik qapısı irəlidədir.","行李":"Mənim baqajım çox ağırdır.","预订":"Mən otaq bron etmək istəyirəm.","房间":"Otaqda pəncərə varmı?","菜单":"Zəhmət olmasa menyunu verin.","好吃":"Bu yemək çox dadlıdır."}
            ensure(Word,{"language_id":zh.id,"unit_id":unit.id,"term":term},{"language_id":zh.id,"unit_id":unit.id,"term":term,"phonetic":pinyin,"translation_en":en,"translation_tr":tr,"translation_az":az_terms[term],"example_sentence":example,"example_en":example_en,"example_tr":example_tr,"example_az":az_examples[term]})
        for step,title2 in [("vocabulary","Learn the words"),("pronunciation","Practice pronunciation"),("grammar","Useful patterns"),("sentence_building","Build a sentence"),("dialogue","Travel dialogue")]:
            ensure(Lesson,{"unit_id":unit.id,"step_type":step},{"unit_id":unit.id,"step_type":step,"title":title2,"content_json":{"intro":description,"level":"B1"}})
    db.session.commit()


if __name__ == "__main__":
    with create_app().app_context():
        seed_catalog()
