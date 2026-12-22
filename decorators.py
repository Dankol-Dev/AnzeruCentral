from datetime import datetime, timezone
from functools import wraps

from flask import abort, render_template
from flask_login import current_user, login_required

from extensions import db
from models import Lesson, Subject, Track, UserEnrollment


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def subscription_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if current_user.has_active_subscription:
            return view(*args, **kwargs)

        trial_ends_at = current_user.trial_ends_at
        if trial_ends_at.tzinfo is None:
            trial_ends_at = trial_ends_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) <= trial_ends_at:
            return view(*args, **kwargs)

        lesson_id = kwargs.get("lesson_id")
        if lesson_id is not None:
            lesson = db.get_or_404(Lesson, lesson_id)
            introductory_lessons = [
                item.id
                for module in lesson.subject.modules
                for item in module.lessons
            ][:2]
            if lesson.id in introductory_lessons:
                return view(*args, **kwargs)
            subject = lesson.subject
        else:
            subject = None

        return render_template("learn/paywall.html", subject=subject), 402

    return wrapped


def section_access_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        track = None
        subject = None

        track_slug = kwargs.get("track_slug")
        if track_slug:
            track = Track.query.filter_by(slug=track_slug).first()

        subject_slug = kwargs.get("subject_slug")
        if subject_slug:
            subject = Subject.query.filter_by(slug=subject_slug).first()
            if subject:
                track = subject.track

        lesson_id = kwargs.get("lesson_id")
        if lesson_id is not None:
            lesson = db.get_or_404(Lesson, lesson_id)
            subject = lesson.subject
            track = subject.track

        if track is None:
            return view(*args, **kwargs)

        enrollment = UserEnrollment.query.filter_by(
            user_id=current_user.id,
            track_id=track.id,
        ).first()
        if not enrollment:
            return render_template(
                "learn/enroll.html",
                track=track,
                subject=subject,
            ), 403

        if enrollment.is_active:
            return view(*args, **kwargs)

        if track_slug:
            return view(*args, **kwargs)

        if subject and lesson_id is not None:
            lessons = [item for module in subject.modules for item in module.lessons]
            lesson = db.get_or_404(Lesson, lesson_id)
            if lesson in lessons[:2]:
                return view(*args, **kwargs)

        if subject and lesson_id is None:
            return view(*args, **kwargs)

        return render_template(
            "learn/paywall.html",
            subject=subject,
            track=track,
        ), 402

    return wrapped
