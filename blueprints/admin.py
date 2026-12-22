from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from werkzeug.utils import secure_filename

from extensions import db
from decorators import admin_required
from forms import ContentForm, LiveSessionForm, SubscriptionForm, UploadForm
from models import Lesson, LiveSession, MediaAsset, Module, Subject, Topic, Track, User
from wtforms.validators import DataRequired, NumberRange

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/")
@admin_required
def dashboard():
    return render_template(
        "admin/dashboard.html",
        track_count=Track.query.count(),
        subject_count=Subject.query.count(),
        student_count=User.query.filter_by(role="student").count(),
        tracks=Track.query.order_by(Track.name).all(),
        subjects=Subject.query.order_by(Subject.name).all(),
        modules=Module.query.order_by(Module.id.desc()).limit(8).all(),
        lessons=Lesson.query.order_by(Lesson.id.desc()).limit(8).all(),
    )


@admin_bp.route("/content/<kind>", methods=["GET", "POST"])
@admin_bp.route("/content/<kind>/<int:item_id>", methods=["GET", "POST"])
@admin_required
def content(kind, item_id=None):
    config = {
        "tracks": (Track, "track"),
        "subjects": (Subject, "subject"),
        "modules": (Module, "module"),
        "lessons": (Lesson, "lesson"),
    }
    if kind not in config:
        abort(404)
    model, label = config[kind]
    item = db.session.get(model, item_id) if item_id else None
    if item_id and item is None:
        abort(404)
    form = ContentForm(obj=item)
    if item:
        form.name.data = item.name if kind in ("tracks", "subjects") else item.title
        if kind == "subjects":
            form.parent_id.data = item.track_id
        elif kind == "modules":
            form.parent_id.data = item.subject_id
        elif kind == "lessons":
            form.parent_id.data = item.module_id
    parent_options = {
        "tracks": [],
        "subjects": [(track.id, track.name) for track in Track.query.order_by(Track.name)],
        "modules": [(subject.id, f"{subject.track.name} · {subject.name}") for subject in Subject.query.order_by(Subject.name)],
        "lessons": [(module.id, f"{module.subject.name} · {module.title}") for module in Module.query.order_by(Module.id)],
    }
    form.parent_id.choices = [(0, "— Select —")] + parent_options[kind]
    form.parent_id.validators = [DataRequired()] if kind != "tracks" else []
    if kind == "lessons":
        form.estimated_duration_minutes.validators = [DataRequired(), NumberRange(min=1, max=600)]

    if request.method == "POST" and request.form.get("action") == "delete":
        if item:
            db.session.delete(item)
            db.session.commit()
            flash(f"{label.title()} deleted.", "success")
        return redirect(url_for("admin.content", kind=kind))

    if form.validate_on_submit():
        item = item or model()
        if kind == "tracks":
            item.name = form.name.data.strip()
            item.slug = form.slug.data.strip() or form.name.data.strip().lower().replace(" ", "-")
            item.description = form.description.data or ""
            item.supports_live_tutoring = form.supports_live_tutoring.data
        elif kind == "subjects":
            item.name = form.name.data.strip()
            item.slug = form.slug.data.strip() or form.name.data.strip().lower().replace(" ", "-")
            item.track_id = form.parent_id.data
            item.description = form.description.data or ""
            item.image_url = form.image_url.data.strip() or ""
            item.icon_class = form.icon_class.data.strip() or "bi-journal-text"
            item.supports_live_tutoring = form.supports_live_tutoring.data
        elif kind == "modules":
            item.title = form.name.data.strip()
            item.subject_id = form.parent_id.data
            item.position = form.position.data or 1
        elif kind == "lessons":
            item.title = form.name.data.strip()
            item.slug = form.slug.data.strip() or form.name.data.strip().lower().replace(" ", "-")
            item.module_id = form.parent_id.data
            item.position = form.position.data or 1
            item.estimated_duration_minutes = form.estimated_duration_minutes.data
            item.content = form.content.data or ""
            item.video_url = form.video_url.data.strip() or None
            item.notes_url = form.notes_url.data.strip() or None
            item.diagram_url = form.diagram_url.data.strip() or None
            item.audio_url = form.audio_url.data.strip() or None
            item.quiz_question = form.quiz_question.data.strip() or None
            item.quiz_answer = form.quiz_answer.data.strip() or None
        if not item_id:
            db.session.add(item)
        db.session.commit()
        flash(f"{label.title()} saved.", "success")
        return redirect(url_for("admin.content", kind=kind))

    if kind == "tracks":
        rows = Track.query.order_by(Track.name).all()
        groups = [{"title": "Education sections", "context": None, "rows": rows}]
    else:
        if kind == "subjects":
            rows = Subject.query.join(Track).order_by(Track.name, Subject.name).all()
        elif kind == "modules":
            rows = Module.query.join(Subject).join(Track).order_by(
                Track.name, Subject.name, Module.position, Module.title
            ).all()
        else:
            rows = Lesson.query.join(Module).join(Subject).join(Track).order_by(
                Track.name, Subject.name, Module.position, Lesson.position, Lesson.title
            ).all()

        groups = []
        groups_by_parent = {}
        for row in rows:
            if kind == "subjects":
                parent_id = row.track_id
                title = row.track.name
                context = None
            elif kind == "modules":
                parent_id = row.subject_id
                title = row.subject.name
                context = row.subject.track.name
            else:
                parent_id = row.module_id
                title = row.module.title
                context = f"{row.module.subject.track.name} · {row.module.subject.name}"

            group = groups_by_parent.get(parent_id)
            if group is None:
                group = {"title": title, "context": context, "rows": []}
                groups_by_parent[parent_id] = group
                groups.append(group)
            group["rows"].append(row)

    return render_template("admin/content.html", kind=kind, label=label, item=item, form=form, groups=groups)


@admin_bp.route("/curriculum", methods=["GET", "POST"])
@admin_required
def curriculum():
    action = request.form.get("action")
    if request.method == "POST":
        if action == "add_subject":
            track = db.session.get(Track, int(request.form.get("track_id", 0)))
            name = request.form.get("name", "").strip()
            if track and name:
                slug = request.form.get("slug", "").strip() or name.lower().replace(" ", "-")
                subject = Subject(
                    track=track,
                    name=name,
                    slug=slug,
                    description=request.form.get("description", "").strip(),
                    image_url=request.form.get("image_url", "").strip(),
                    icon_class=request.form.get("icon_class", "").strip() or "bi-journal-text",
                    supports_live_tutoring=request.form.get("supports_live_tutoring") == "on",
                )
                db.session.add(subject)
                db.session.commit()
                flash("Subject added.", "success")
            return redirect(url_for("admin.curriculum"))

        if action == "add_module":
            subject = db.session.get(Subject, int(request.form.get("subject_id", 0)))
            name = request.form.get("title", "").strip()
            if subject and name:
                position = Module.query.filter_by(subject_id=subject.id).count() + 1
                db.session.add(Module(subject=subject, title=name, position=position))
                db.session.commit()
                flash("Module added.", "success")
            return redirect(url_for("admin.curriculum"))

        if action == "add_topic":
            module = db.session.get(Module, int(request.form.get("module_id", 0)))
            name = request.form.get("title", "").strip()
            if module and name:
                position = Topic.query.filter_by(module_id=module.id).count() + 1
                db.session.add(Topic(module=module, title=name, position=position))
                db.session.commit()
                flash("Topic added.", "success")
            return redirect(url_for("admin.curriculum"))

        if action == "add_sublesson":
            topic = db.session.get(Topic, int(request.form.get("topic_id", 0)))
            name = request.form.get("title", "").strip()
            if topic and name:
                position = Lesson.query.filter_by(topic_id=topic.id).count() + 1
                lesson = Lesson(
                    module=topic.module,
                    topic=topic,
                    title=name,
                    slug=request.form.get("slug", "").strip() or f"{topic.module.subject.slug}-{topic.module.position}-{topic.position}-{position}",
                    position=position,
                    order_index=position,
                    hero_banner_image=request.form.get("hero_banner_image", "").strip() or None,
                    html_content=request.form.get("html_content", "").strip(),
                    content=request.form.get("html_content", "").strip(),
                    video_url=request.form.get("video_url", "").strip() or None,
                    pdf_resource_url=request.form.get("pdf_resource_url", "").strip() or None,
                    notes_url=request.form.get("pdf_resource_url", "").strip() or None,
                    diagram_image_url=request.form.get("diagram_image_url", "").strip() or None,
                    diagram_url=request.form.get("diagram_image_url", "").strip() or None,
                    audio_url=request.form.get("audio_url", "").strip() or None,
                )
                db.session.add(lesson)
                db.session.commit()
                flash("Sub-lesson added.", "success")
            return redirect(url_for("admin.curriculum"))

    return render_template(
        "admin/curriculum.html",
        tracks=Track.query.order_by(Track.name).all(),
        subjects=Subject.query.order_by(Subject.name).all(),
    )


@admin_bp.route("/sessions", methods=["GET", "POST"])
@admin_required
def sessions():
    form = LiveSessionForm()
    eligible_subjects = Subject.query.join(Subject.track).filter(
        Track.supports_live_tutoring.is_(True),
        Subject.supports_live_tutoring.is_(True),
    ).order_by(Subject.name).all()
    form.subject_id.choices = [(subject.id, f"{subject.track.name} · {subject.name}") for subject in eligible_subjects]
    if form.validate_on_submit():
        meeting_url = form.meeting_url.data.strip()
        if not meeting_url.startswith(("https://", "http://")):
            form.meeting_url.errors.append("Enter a valid http or https meeting URL.")
        else:
            db.session.add(LiveSession(
                subject_id=form.subject_id.data,
                title=form.title.data.strip(),
                starts_at=form.starts_at.data,
                tutor_name=form.tutor_name.data.strip(),
                meeting_url=meeting_url,
            ))
            db.session.commit()
            flash("Live class added.", "success")
            return redirect(url_for("admin.sessions"))
    sessions = LiveSession.query.order_by(LiveSession.starts_at.desc()).all()
    return render_template("admin/sessions.html", form=form, sessions=sessions)


@admin_bp.route("/uploads", methods=["GET", "POST"])
@admin_required
def uploads():
    form = UploadForm()
    if form.validate_on_submit():
        file = form.file.data
        filename = secure_filename(file.filename or "")
        allowed = {
            "notes": {"pdf", "docx"},
            "diagrams": {"png", "jpg", "jpeg", "svg"},
            "videos": {"mp4"},
            "audio": {"mp3"},
        }
        extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if extension not in allowed[form.category.data]:
            form.file.errors.append("That file type is not allowed for the selected media category.")
        else:
            stored_name = f"{uuid4().hex}_{filename}"
            destination = Path(current_app.config["UPLOAD_FOLDER"]) / stored_name
            file.save(destination)
            db.session.add(MediaAsset(
                title=form.title.data.strip(),
                category=form.category.data,
                filename=stored_name,
            ))
            db.session.commit()
            flash("File uploaded.", "success")
            return redirect(url_for("admin.uploads"))
    assets = MediaAsset.query.order_by(MediaAsset.uploaded_at.desc()).all()
    return render_template("admin/uploads.html", form=form, assets=assets)


@admin_bp.route("/students", methods=["GET", "POST"])
@admin_required
def students():
    form = SubscriptionForm()
    users = User.query.filter_by(role="student").order_by(User.name).all()
    form.user_id.choices = [(user.id, f"{user.name} · {user.email or user.phone_number or 'No contact'}") for user in users]
    if form.validate_on_submit():
        user = db.session.get(User, form.user_id.data)
        if not user or form.days.data < 1:
            abort(400)
        current_end = user.subscription_ends_at
        if current_end and current_end.tzinfo is None:
            current_end = current_end.replace(tzinfo=timezone.utc)
        start = max(datetime.now(timezone.utc), current_end) if current_end else datetime.now(timezone.utc)
        user.subscription_status = "ACTIVE"
        user.subscription_ends_at = start + timedelta(days=form.days.data)
        db.session.commit()
        flash(f"Subscription updated for {user.name}.", "success")
        return redirect(url_for("admin.students"))
    return render_template("admin/students.html", users=users, form=form)


@admin_bp.route("/sessions/<int:session_id>/delete", methods=["POST"])
@admin_required
def delete_session(session_id):
    live_session = db.get_or_404(LiveSession, session_id)
    db.session.delete(live_session)
    db.session.commit()
    flash("Live class removed.", "success")
    return redirect(url_for("admin.sessions"))
