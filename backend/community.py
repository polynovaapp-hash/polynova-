from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload

from backend import db
from models import Comment, Follow, Language, Like, Post, User, UserLanguage
from .localization import t
from .xp import award_xp

community_bp = Blueprint("community", __name__, url_prefix="/community")
POST_LIMIT = 500
COMMENT_LIMIT = 300


def _flash(message, category="info"):
    flash(t(message, current_user.explanation_lang), category)


def _feed_data():
    following_ids = {
        row.followed_id for row in Follow.query.filter_by(follower_id=current_user.id).all()
    }
    posts = (
        Post.query.options(
            joinedload(Post.user), joinedload(Post.language),
            selectinload(Post.comments).joinedload(Comment.user),
        )
        .order_by(Post.created_at.desc(), Post.id.desc())
        .limit(60).all()
    )
    post_ids = [post.id for post in posts]
    like_counts = dict(
        db.session.query(Like.post_id, func.count(Like.id))
        .filter(Like.post_id.in_(post_ids)).group_by(Like.post_id).all()
    ) if post_ids else {}
    liked_ids = {
        row.post_id for row in Like.query.filter(
            Like.user_id == current_user.id, Like.post_id.in_(post_ids)
        ).all()
    } if post_ids else set()
    excluded = following_ids | {current_user.id}
    people = User.query.filter(User.id.notin_(excluded)).order_by(
        User.total_xp.desc(), User.username.asc()
    ).limit(8).all()
    active_languages = {}
    author_ids = {post.user_id for post in posts}
    if author_ids:
        rows = db.session.query(UserLanguage.user_id, Language.name, Language.flag_emoji,
                                UserLanguage.current_level, UserLanguage.primary_goal).join(
            Language, Language.id == UserLanguage.language_id
        ).filter(UserLanguage.user_id.in_(author_ids), UserLanguage.is_active.is_(True)).all()
        active_languages = {row.user_id: row for row in rows}
    return posts, following_ids, like_counts, liked_ids, people, active_languages


@community_bp.get("/")
@login_required
def index():
    posts, following_ids, like_counts, liked_ids, people, active_languages = _feed_data()
    languages = Language.query.join(UserLanguage, UserLanguage.language_id == Language.id).filter(
        UserLanguage.user_id == current_user.id
    ).order_by(UserLanguage.is_active.desc(), Language.name.asc()).all()
    return render_template(
        "community.html", posts=posts, following_ids=following_ids,
        like_counts=like_counts, liked_ids=liked_ids, people=people, languages=languages,
        active_languages=active_languages,
    )


@community_bp.post("/posts")
@login_required
def create_post():
    body = request.form.get("body", "").strip()
    post_type = request.form.get("post_type", "note")
    language_id = request.form.get("language_id", type=int)
    if not body or len(body) > POST_LIMIT:
        _flash("Write a post of 1 to 500 characters.", "error")
        return redirect(url_for("community.index"))
    if post_type not in {"note", "achievement"}:
        abort(400)
    language = None
    if language_id:
        language = Language.query.join(UserLanguage, UserLanguage.language_id == Language.id).filter(
            UserLanguage.user_id == current_user.id, Language.id == language_id
        ).first()
        if language is None:
            abort(400)
    is_first_post = Post.query.filter_by(user_id=current_user.id).count() == 0
    post = Post(user_id=current_user.id, body=body, language=language, post_type=post_type)
    db.session.add(post)
    db.session.flush()
    rewarded = False
    if is_first_post:
        # A fixed per-user source reference and the XPHistory unique key prevent repeat rewards.
        rewarded = award_xp(current_user, "community_post", "first-community-post", amount=10)
    db.session.commit()
    _flash("Post shared. Your first community post earned 10 XP." if rewarded else "Post shared.", "success")
    return redirect(url_for("community.index"))


@community_bp.post("/posts/<int:post_id>/delete")
@login_required
def delete_post(post_id):
    post = Post.query.filter_by(id=post_id, user_id=current_user.id).first_or_404()
    db.session.delete(post)
    db.session.commit()
    _flash("Your post was deleted.", "success")
    return redirect(url_for("community.index"))


@community_bp.post("/posts/<int:post_id>/like")
@login_required
def toggle_like(post_id):
    post = db.session.get(Post, post_id)
    if post is None:
        abort(404)
    like = Like.query.filter_by(user_id=current_user.id, post_id=post_id).first()
    if like:
        db.session.delete(like)
        _flash("Like removed.", "info")
    else:
        db.session.add(Like(user_id=current_user.id, post_id=post_id))
        _flash("Post liked.", "success")
    db.session.commit()
    return redirect(url_for("community.index"))


@community_bp.post("/posts/<int:post_id>/comments")
@login_required
def create_comment(post_id):
    post = db.session.get(Post, post_id)
    if post is None:
        abort(404)
    body = request.form.get("body", "").strip()
    if not body or len(body) > COMMENT_LIMIT:
        _flash("Write a comment of 1 to 300 characters.", "error")
        return redirect(url_for("community.index"))
    db.session.add(Comment(user_id=current_user.id, post_id=post.id, body=body))
    db.session.commit()
    _flash("Comment added.", "success")
    return redirect(url_for("community.index"))


@community_bp.post("/comments/<int:comment_id>/delete")
@login_required
def delete_comment(comment_id):
    comment = Comment.query.filter_by(id=comment_id, user_id=current_user.id).first_or_404()
    db.session.delete(comment)
    db.session.commit()
    _flash("Your comment was deleted.", "success")
    return redirect(url_for("community.index"))


@community_bp.post("/users/<int:user_id>/follow")
@login_required
def toggle_follow(user_id):
    if user_id == current_user.id:
        _flash("You cannot follow your own profile.", "error")
        return redirect(url_for("community.profile", user_id=current_user.id))
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    follow = Follow.query.filter_by(follower_id=current_user.id, followed_id=user_id).first()
    if follow:
        db.session.delete(follow)
        _flash("You unfollowed this learner.", "info")
    else:
        db.session.add(Follow(follower_id=current_user.id, followed_id=user_id))
        _flash("You are now following this learner.", "success")
    db.session.commit()
    profile_target = url_for("community.profile", user_id=user_id)
    return redirect(profile_target if request.form.get("next") == profile_target else url_for("community.index"))


@community_bp.get("/users/<int:user_id>")
@login_required
def profile(user_id):
    person = db.session.get(User, user_id)
    if person is None:
        abort(404)
    active_language = UserLanguage.query.options(joinedload(UserLanguage.language)).filter_by(
        user_id=person.id, is_active=True
    ).first()
    posts = Post.query.options(joinedload(Post.language)).filter_by(user_id=person.id).order_by(
        Post.created_at.desc(), Post.id.desc()
    ).limit(40).all()
    follower_count = Follow.query.filter_by(followed_id=person.id).count()
    following_count = Follow.query.filter_by(follower_id=person.id).count()
    is_following = person.id != current_user.id and Follow.query.filter_by(
        follower_id=current_user.id, followed_id=person.id
    ).first() is not None
    post_ids = [post.id for post in posts]
    like_counts = dict(db.session.query(Like.post_id, func.count(Like.id)).filter(
        Like.post_id.in_(post_ids)
    ).group_by(Like.post_id).all()) if post_ids else {}
    return render_template(
        "profile.html", person=person, active_language=active_language, posts=posts,
        follower_count=follower_count, following_count=following_count,
        is_following=is_following, like_counts=like_counts,
    )


@community_bp.post("/profile")
@login_required
def update_profile():
    bio = request.form.get("bio", "").strip()
    explanation_lang = request.form.get("explanation_lang", "en")
    if len(bio) > 240:
        _flash("Your bio must be 240 characters or fewer.", "error")
        return redirect(url_for("community.profile", user_id=current_user.id))
    if explanation_lang not in {"en", "tr", "az"}:
        abort(400)
    current_user.bio = bio
    current_user.explanation_lang = explanation_lang
    from flask import session
    session["explanation_lang"] = explanation_lang
    session["lang"] = explanation_lang
    db.session.commit()
    _flash("Profile updated.", "success")
    return redirect(url_for("community.profile", user_id=current_user.id))
