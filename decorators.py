from datetime import datetime, timezone
from functools import wraps

from flask import abort, render_template
from flask_login import current_user, login_required

from extensions import db
from models import Lesson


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
