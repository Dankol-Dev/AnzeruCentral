from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename

from extensions import db
from forms import (
    ChangePasswordForm,
    LoginForm,
    ProfileForm,
    RegisterForm,
    normalize_regional_phone,
)
from models import Subject, Track, User, UserEnrollment

auth_bp = Blueprint("auth", __name__)
MAX_AVATAR_BYTES = 2 * 1024 * 1024
AVATAR_PREFIX = "/static/uploads/avatars/"


@auth_bp.before_request
def keep_admin_in_admin_area():
    if (
        current_user.is_authenticated
        and current_user.is_admin
        and request.endpoint in {"auth.register", "auth.profile"}
    ):
        return redirect(url_for("admin.dashboard"))


def _safe_next_url():
    candidate = request.args.get("next") or session.pop("redirect_after_login", "")
    if (
        not candidate
        or not candidate.startswith("/")
        or candidate.startswith("//")
        or "\\" in candidate
    ):
        return None
    if urlsplit(candidate).scheme or urlsplit(candidate).netloc:
        return None
    return candidate


def _read_avatar_upload(upload):
    if not upload or not upload.filename:
        return None, None, None

    extension = Path(secure_filename(upload.filename)).suffix.lower()
    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        return None, None, "Choose a JPG, PNG, or WebP image."

    content = upload.stream.read(MAX_AVATAR_BYTES + 1)
    upload.stream.seek(0)
    if len(content) > MAX_AVATAR_BYTES:
        return None, None, "Profile pictures must be no larger than 2 MB."

    valid_signature = (
        (extension in {".jpg", ".jpeg"} and content.startswith(b"\xff\xd8\xff"))
        or (extension == ".png" and content.startswith(b"\x89PNG\r\n\x1a\n"))
        or (extension == ".webp" and content[:4] == b"RIFF" and content[8:12] == b"WEBP")
    )
    if not valid_signature:
        return None, None, "The selected file is not a valid image of that type."
    return content, extension, None


def _save_avatar(user_id, content, extension):
    avatar_directory = Path(current_app.config["UPLOAD_FOLDER"]) / "avatars"
    avatar_directory.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
    filename = secure_filename(f"user_{user_id}_{timestamp}_{uuid4().hex[:8]}{extension}")
    destination = avatar_directory / filename
    with destination.open("xb") as avatar_file:
        avatar_file.write(content)
    return url_for("static", filename=f"uploads/avatars/{filename}"), destination


def _delete_avatar(avatar_url):
    if not avatar_url or not avatar_url.startswith(AVATAR_PREFIX):
        return
    filename = avatar_url[len(AVATAR_PREFIX):]
    if not filename or Path(filename).name != filename:
        return
    avatar_path = Path(current_app.config["UPLOAD_FOLDER"]) / "avatars" / filename
    if avatar_path.is_file():
        avatar_path.unlink()


def _populate_profile_form(form, user):
    form.name.data = user.name
    form.email.data = user.email or ""
    country_code = user.phone_country_code or "+265"
    form.phone_country_code.data = country_code
    phone_number = user.phone_number or ""
    form.phone_number.data = phone_number[len(country_code):] if phone_number.startswith(country_code) else phone_number
    form.bio.data = user.bio or ""
    form.interests.data = [subject.id for subject in user.interests]


@auth_bp.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("learn.my_home"))
    return render_template("home.html", tracks=Track.query.order_by(Track.id).all())


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(_safe_next_url() or url_for("learn.dashboard"))
    form = RegisterForm()
    tracks = Track.query.order_by(Track.name).all()
    form.sections.choices = [(track.id, track.name) for track in tracks]

    if form.validate_on_submit():
        email = (form.email.data or "").strip().lower() or None
        phone_value = (form.phone_number.data or "").strip()
        phone_number = normalize_regional_phone(form.phone_country_code.data, phone_value) if phone_value else None
        duplicate = False
        if email and db.session.scalar(select(User.id).where(func.lower(User.email) == email)):
            form.email.errors.append("An account with this email already exists.")
            duplicate = True
        if phone_number and db.session.scalar(select(User.id).where(User.phone_number == phone_number)):
            form.phone_number.errors.append("An account with this mobile number already exists.")
            duplicate = True

        if not duplicate:
            selected_track_id = form.sections.data
            user = User(
                name=form.name.data.strip(),
                email=email,
                phone_country_code=form.phone_country_code.data if phone_number else None,
                phone_number=phone_number,
                trial_ends_at=User.trial_expiry(),
            )
            user.set_password(form.password.data)
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("An account already uses that email or mobile number.", "danger")
            else:
                enrolled = UserEnrollment(
                    user_id=user.id,
                    track_id=selected_track_id,
                    enrolled_at=datetime.now(timezone.utc),
                    trial_ends_at=datetime.now(timezone.utc) + timedelta(days=7),
                    plan_type="FREE_TRIAL",
                    subscription_status="TRIAL",
                )
                db.session.add(enrolled)
                db.session.commit()
                login_user(user)
                flash("Your 7-day trial has started.", "success")
                return redirect(_safe_next_url() or url_for("learn.dashboard"))
    return render_template("auth/register.html", form=form, tracks=tracks)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        if current_user.is_admin:
            return redirect(url_for("admin.dashboard"))
        return redirect(_safe_next_url() or url_for("learn.dashboard"))
    form = LoginForm()
    if form.validate_on_submit():
        identifier = form.identifier.data.strip()
        if "@" in identifier:
            user = db.session.scalar(select(User).where(func.lower(User.email) == identifier.lower()))
        else:
            try:
                phone_number = normalize_regional_phone(form.phone_country_code.data, identifier)
            except ValueError:
                user = None
            else:
                user = db.session.scalar(select(User).where(User.phone_number == phone_number))
        if user and user.check_password(form.password.data):
            login_user(user)
            if user.is_admin:
                return redirect(url_for("admin.dashboard"))
            next_url = _safe_next_url()
            return redirect(next_url or url_for("learn.dashboard"))
        flash("Email, mobile number, or password was not recognised.", "danger")
    return render_template("auth/login.html", form=form)


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    profile_form = ProfileForm()
    password_form = ChangePasswordForm()
    subjects = Subject.query.join(Subject.track).order_by(Track.name, Subject.name).all()
    profile_form.interests.choices = [(subject.id, f"{subject.track.name} · {subject.name}") for subject in subjects]

    action = request.form.get("action")
    if request.method == "POST" and action not in {"profile", "password"}:
        abort(400)
    if request.method == "GET" or action == "password":
        _populate_profile_form(profile_form, current_user)

    def render_profile():
        return render_template(
            "auth/profile.html",
            profile_form=profile_form,
            password_form=password_form,
            subjects=subjects,
        )

    if request.method == "POST" and action == "password":
        if password_form.validate_on_submit():
            if not current_user.check_password(password_form.current_password.data):
                flash("Current password did not match.", "danger")
            else:
                current_user.set_password(password_form.new_password.data)
                db.session.commit()
                flash("Password updated.", "success")
                return redirect(url_for("auth.profile"))
        return render_profile()

    if request.method == "POST" and profile_form.validate_on_submit():
        email = (profile_form.email.data or "").strip().lower() or None
        phone_value = (profile_form.phone_number.data or "").strip()
        phone_number = normalize_regional_phone(profile_form.phone_country_code.data, phone_value) if phone_value else None

        duplicate_email = email and db.session.scalar(select(User.id).where(
            User.id != current_user.id,
            func.lower(User.email) == email,
        ))
        duplicate_phone = phone_number and db.session.scalar(select(User.id).where(
            User.id != current_user.id,
            User.phone_number == phone_number,
        ))
        if duplicate_email:
            profile_form.email.errors.append("An account with this email already exists.")
        if duplicate_phone:
            profile_form.phone_number.errors.append("An account with this mobile number already exists.")

        avatar_content, avatar_extension, avatar_error = _read_avatar_upload(profile_form.avatar.data)
        if avatar_error:
            profile_form.avatar.errors.append(avatar_error)

        if not duplicate_email and not duplicate_phone and not avatar_error:
            previous_avatar = current_user.avatar_url
            new_avatar_url = None
            new_avatar_path = None
            if avatar_content is not None:
                try:
                    new_avatar_url, new_avatar_path = _save_avatar(
                        current_user.id, avatar_content, avatar_extension
                    )
                except OSError:
                    current_app.logger.exception("Unable to save profile picture for user %s", current_user.id)
                    profile_form.avatar.errors.append("The profile picture could not be saved.")
                    return render_profile()

            current_user.name = profile_form.name.data.strip()
            current_user.email = email
            current_user.phone_country_code = profile_form.phone_country_code.data if phone_number else None
            current_user.phone_number = phone_number
            current_user.bio = (profile_form.bio.data or "").strip() or None
            current_user.interests = Subject.query.filter(Subject.id.in_(profile_form.interests.data)).all()
            if new_avatar_url:
                current_user.avatar_url = new_avatar_url
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                if new_avatar_path and new_avatar_path.is_file():
                    new_avatar_path.unlink()
                current_app.logger.exception("Profile contact details conflicted while saving user %s", current_user.id)
                flash("Profile could not be saved because those contact details are already in use.", "danger")
                return render_profile()

            if new_avatar_url and previous_avatar != new_avatar_url:
                _delete_avatar(previous_avatar)
            flash("Profile updated.", "success")
            return redirect(url_for("auth.profile"))
    return render_profile()


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    if current_user.is_authenticated:
        logout_user()
    return redirect(url_for("auth.home"))
