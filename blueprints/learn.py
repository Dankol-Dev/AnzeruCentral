from datetime import datetime, timezone

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import or_

from extensions import db
from decorators import subscription_required
from forms import FlaskForm
from models import Lesson, LiveSession, Subject, Track
from wtforms import StringField, SubmitField
from wtforms.validators import DataRequired

learn_bp = Blueprint("learn", __name__)


class QuizForm(FlaskForm):
    answer = StringField("Your answer", validators=[DataRequired()])
    submit = SubmitField("Check answer")


@learn_bp.route("/dashboard")
@login_required
def dashboard():
    tracks = Track.query.order_by(Track.id).all()
    subjects = current_user.interests
    return render_template("learn/dashboard.html", tracks=tracks, subjects=subjects)


@learn_bp.route("/tracks/<track_slug>")
@login_required
def track(track_slug):
    selected_track = Track.query.filter_by(slug=track_slug).first_or_404()
    return render_template("learn/track.html", track=selected_track)


@learn_bp.route("/search")
@login_required
def search():
    query = request.args.get("q", "").strip()
    subjects = []
    if query:
        subjects = Subject.query.filter(
            or_(Subject.name.ilike(f"%{query}%"), Subject.description.ilike(f"%{query}%"))
        ).order_by(Subject.name).all()
    return render_template("learn/search.html", query=query, results=subjects)


@learn_bp.route("/subscribe")
@login_required
def subscribe():
    return render_template("learn/subscribe.html")


@learn_bp.route("/upgrade")
@login_required
def paywall():
    return redirect(url_for("learn.subscribe"))


@learn_bp.route("/learn/<subject_slug>")
@login_required
def subject(subject_slug):
    selected_subject = Subject.query.filter_by(slug=subject_slug).first_or_404()
    lessons = [lesson for module in selected_subject.modules for lesson in module.lessons]
    if not lessons:
        return render_template("learn/subject.html", subject=selected_subject, lesson=None, lessons=[], quiz_form=QuizForm(), sessions=[], active_lesson=None)
    first_lesson = lessons[0]
    sessions = LiveSession.query.filter(
        LiveSession.subject_id == selected_subject.id,
        LiveSession.starts_at >= datetime.now(timezone.utc).replace(tzinfo=None),
    ).order_by(LiveSession.starts_at).limit(4).all()
    return render_template(
        "learn/subject.html",
        subject=selected_subject,
        lesson=first_lesson,
        active_lesson=first_lesson,
        lessons=lessons,
        lesson_index=0,
        previous_lesson=None,
        next_lesson=lessons[1] if len(lessons) > 1 else None,
        quiz_form=QuizForm(),
        sessions=sessions,
    )


@learn_bp.route("/learn/<subject_slug>/lesson/<int:lesson_id>", methods=["GET", "POST"])
@subscription_required
def lesson(subject_slug, lesson_id):
    selected_subject = Subject.query.filter_by(slug=subject_slug).first_or_404()
    lesson_item = db.get_or_404(Lesson, lesson_id)
    if lesson_item.subject.id != selected_subject.id:
        abort(404)
    lessons = [lesson for module in selected_subject.modules for lesson in module.lessons]
    lesson_index = lessons.index(lesson_item)
    previous_lesson = lessons[lesson_index - 1] if lesson_index else None
    next_lesson = lessons[lesson_index + 1] if lesson_index + 1 < len(lessons) else None
    quiz_form = QuizForm()
    if quiz_form.validate_on_submit() and lesson_item.quiz_answer:
        if quiz_form.answer.data.strip().casefold() == lesson_item.quiz_answer.strip().casefold():
            flash("Correct.", "success")
        else:
            flash("Try again.", "warning")
        return redirect(url_for("learn.lesson", subject_slug=subject_slug, lesson_id=lesson_id))

    return render_template(
        "learn/subject.html",
        subject=selected_subject,
        lesson=lesson_item,
        lessons=lessons,
        lesson_index=lesson_index,
        previous_lesson=previous_lesson,
        next_lesson=next_lesson,
        quiz_form=quiz_form,
        sessions=LiveSession.query.filter(
            LiveSession.subject_id == selected_subject.id,
            LiveSession.starts_at >= datetime.now(timezone.utc).replace(tzinfo=None),
        ).order_by(LiveSession.starts_at).limit(4).all(),
    )


@learn_bp.route("/learn/<subject_slug>/lesson/<int:lesson_id>/complete", methods=["POST"])
@subscription_required
def complete_lesson(subject_slug, lesson_id):
    subject = Subject.query.filter_by(slug=subject_slug).first_or_404()
    lesson = db.get_or_404(Lesson, lesson_id)
    if lesson.subject.id != subject.id:
        abort(404)
    if lesson not in current_user.completed_lessons:
        current_user.completed_lessons.append(lesson)
        db.session.commit()
    flash("Lesson completed.", "success")
    return redirect(url_for("learn.lesson", subject_slug=subject_slug, lesson_id=lesson_id))
