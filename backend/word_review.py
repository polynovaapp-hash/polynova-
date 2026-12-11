from datetime import datetime,timedelta,timezone
from backend import db
from models import UserWord,Word
from .xp import award_xp

def shown_translation(word,lang):
    if lang=="az":return word.translation_az or word.translation_tr or word.translation_en
    if lang=="tr":return word.translation_tr or word.translation_en
    return word.translation_en or word.translation_tr

def shown_example(word,lang):
    if lang=="az":return word.example_az or word.example_tr or word.example_en
    if lang=="tr":return word.example_tr or word.example_en
    return word.example_en or word.example_tr

def update_word(user,word,correct):
    item=UserWord.query.filter_by(user_id=user.id,word_id=word.id).first()
    if item is None:
        item=UserWord(user_id=user.id,word_id=word.id,status="New",correct_streak=0,wrong_count=0);db.session.add(item);db.session.flush()
    now=datetime.now(timezone.utc)
    if not correct:
        item.wrong_count+=1;item.correct_streak=0;item.status="Needs Review"
        item.next_review_at=now+timedelta(hours=max(1,24//max(1,min(item.wrong_count,24))))
        return item
    item.correct_streak+=1
    old_rank={"New":0,"Learning":1,"Needs Review":2,"Mastered":3}.get(item.status,0)
    proposed="Mastered" if item.correct_streak>=4 else ("Needs Review" if item.correct_streak>=2 else "Learning")
    new_rank={"Learning":1,"Needs Review":2,"Mastered":3}[proposed]
    if new_rank>=old_rank:item.status=proposed
    item.next_review_at=now+timedelta(days={1:1,2:3,3:7}.get(item.correct_streak,14 if item.correct_streak==4 else 30))
    if item.status=="Mastered" and item.mastered_at is None:
        item.mastered_at=now;award_xp(user,"mastered_word",word.id)
    award_xp(user,"new_word",word.id)
    return item
