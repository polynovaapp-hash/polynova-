"""Idempotently seed Polynova's language catalog and Chinese B1 travel prototype."""
from backend import create_app, db
from models import Language, PlacementQuestion, Unit, Word, Lesson, QuizQuestion, RoomQuizQuestion

app=create_app()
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
with app.app_context():
    db.create_all()
    for code,name,flag in LANGUAGES: ensure(Language,{"code":code},{"code":code,"name":name,"flag_emoji":flag})
    db.session.flush()
    zh=Language.query.filter_by(code="zh").one()
    # Remove only the exact demo question text previously shipped by seed.py/fallbacks.
    legacy_questions={
        "你好是什么意思？", "我每天学习中文。句子里“每天”是什么意思？", "请问，机场在哪里？",
        "如果我提前预订，就可以拿到折扣。", "尽管航班延误，乘客仍然耐心等候。", "他把行程安排得井井有条，令人叹服。",
        "こんにちはの意味は何ですか？", "毎朝、日本語を勉強します。「毎朝」はどういう意味ですか？",
        "空港までどうやって行けばいいですか？", "予約を変更したいのですが、可能でしょうか。",
        "悪天候にもかかわらず、予定どおり会議が行われた。", "彼女は複雑な状況を冷静に分析し、妥当な結論を導き出した。",
        "你好 means…", "谢谢 means…", "请问，机场在哪里？ means…", "我已经预订了房间 means…",
        "尽管航班延误，我们仍然出发 means…", "他把行程安排得井井有条 means…",
        "Привет means…", "Спасибо means…", "Где находится аэропорт? means…", "Я уже забронировал номер means…",
        "Несмотря на задержку рейса, мы вылетели means…", "Он тщательно спланировал маршрут means…",
        "Ciao means…", "Grazie means…", "Dov'è l'aeroporto? means…", "Ho già prenotato una camera means…",
        "Nonostante il ritardo, siamo partiti means…", "Ha organizzato l'itinerario meticolosamente means…",
        "Hola means…", "Gracias means…", "¿Dónde está el aeropuerto? means…", "Ya he reservado una habitación means…",
        "A pesar del retraso, salimos means…", "Organizó el itinerario meticulosamente means…",
        "こんにちは means…", "ありがとう means…", "空港はどこですか？ means…", "部屋を予約しました means…",
        "フライトが遅れたにもかかわらず、出発しました means…", "彼は旅程を入念に組み立てました means…",
        "Здравствуйте! Как вас зовут?", "Привет!", "Ciao! Come ti chiami?", "¡Hola! ¿Cómo te llamas?", "こんにちは！お名前は何ですか？",
        "你好！请问，车站在哪里？", "Здравствуйте! Где находится станция?", "Buongiorno! Dov'è la stazione?", "¡Hola! ¿Dónde está la estación?", "こんにちは！駅はどこですか？",
        "欢迎光临！您想点什么？", "Добро пожаловать! Что вы хотите заказать?", "Benvenuto! Che cosa desideri ordinare?", "¡Bienvenido! ¿Qué desea pedir?", "いらっしゃいませ。何をご注文ですか？",
        "您好！您预订了房间吗？", "Здравствуйте! Вы забронировали номер?", "Buongiorno! Ha prenotato una camera?", "¡Buenas tardes! ¿Tiene una reserva?", "こんにちは。部屋を予約しましたか？",
        "我们来练习本单元的词语。你想用哪个词造句？", "Давайте потренируем слова этого урока. Какое слово вы хотите использовать?",
        "Facciamo pratica con le parole di questa unità. Quale parola vuoi usare?", "Practiquemos las palabras de esta unidad. ¿Qué palabra quieres usar?",
        "このユニットの言葉を練習しましょう。どの言葉を使いたいですか？",
        "你好 means…", "谢谢 means…", "请 means…", "再见 means…", "机场 means…",
        "Привет means…", "Спасибо means…", "Пожалуйста means…", "До свидания means…", "Аэропорт means…",
        "Ciao means…", "Grazie means…", "Per favore means…", "Arrivederci means…", "Aeroporto means…",
        "Hola means…", "Gracias means…", "Por favor means…", "Adiós means…", "Aeropuerto means…",
        "こんにちは means…", "ありがとう means…", "お願いします means…", "さようなら means…", "空港 means…",
    }
    old_placement=PlacementQuestion.query.filter(PlacementQuestion.question_text.in_(legacy_questions)).all()
    for question in old_placement:
        if question.question_text in legacy_questions:
            db.session.delete(question)
    RoomQuizQuestion.query.filter(RoomQuizQuestion.question_text.in_(legacy_questions)).delete(synchronize_session=False)
    QuizQuestion.query.filter(QuizQuestion.question_text.like("%: sample question %")).delete(synchronize_session=False)
    # Earlier learning-path scaffolding also synthesized one generic quiz item per word.
    for question in QuizQuestion.query.filter(QuizQuestion.question_text.like("What does % mean?")).all():
        words=Word.query.filter_by(unit_id=question.unit_id).all()
        if any(question.question_text == f"What does {word.term} mean?" and
               question.explanation_en == f"{word.term} means {word.translation_en}." for word in words):
            db.session.delete(question)
    db.session.flush()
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
    print("Seed complete: 5 learning languages, 4 Chinese B1 travel units, lessons and vocabulary. Questions are managed in the admin panel.")
