from datetime import datetime, timedelta, timezone
from math import ceil

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db

user_interests = db.Table(
    "user_interests",
    db.Column("user_id", db.Integer, db.ForeignKey("users.id"), primary_key=True),
    db.Column("subject_id", db.Integer, db.ForeignKey("subjects.id"), primary_key=True),
)

lesson_completions = db.Table(
    "lesson_completions",
    db.Column("user_id", db.Integer, db.ForeignKey("users.id"), primary_key=True),
    db.Column("lesson_id", db.Integer, db.ForeignKey("lessons.id"), primary_key=True),
    db.Column("completed_at", db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)),
)

enrollment_subjects = db.Table(
    "enrollment_subjects",
    db.Column("enrollment_id", db.Integer, db.ForeignKey("user_enrollments.id"), primary_key=True),
    db.Column("subject_id", db.Integer, db.ForeignKey("subjects.id"), primary_key=True),
)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=True, index=True)
    phone_country_code = db.Column(db.String(6))
    phone_number = db.Column(db.String(20), unique=True, nullable=True, index=True)
    avatar_url = db.Column(db.String(255))
    bio = db.Column(db.String(150))
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="student")
    subscription_status = db.Column(db.String(20), nullable=False, default="TRIAL")
    trial_ends_at = db.Column(db.DateTime, nullable=False)
    subscription_ends_at = db.Column(db.DateTime)
    interests = db.relationship("Subject", secondary=user_interests, back_populates="interested_users")
    completed_lessons = db.relationship("Lesson", secondary=lesson_completions, back_populates="completed_by")
    enrollments = db.relationship("UserEnrollment", back_populates="user", cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self):
        return self.role == "admin"

    @property
    def trial_days_remaining(self):
        if self.has_active_subscription:
            return None
        now = datetime.now(timezone.utc)
        expiry = self.trial_ends_at
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        return max(0, ceil((expiry - now).total_seconds() / 86400))

    @property
    def trial_expired(self):
        expiry = self.trial_ends_at
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) > expiry

    @property
    def has_active_subscription(self):
        if self.subscription_status != "ACTIVE":
            return False
        if self.subscription_ends_at is None:
            return True
        expiry = self.subscription_ends_at
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) <= expiry

    @staticmethod
    def trial_expiry():
        return datetime.now(timezone.utc) + timedelta(days=7)


class Track(db.Model):
    __tablename__ = "tracks"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    slug = db.Column(db.String(140), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    icon = db.Column(db.String(80), nullable=False, default="bi-book")
    supports_live_tutoring = db.Column(db.Boolean, nullable=False, default=False)
    monthly_price_self_paced = db.Column(db.Integer, nullable=True)
    monthly_price_live = db.Column(db.Integer, nullable=True)
    currency = db.Column(db.String(10), nullable=False, default="MK")
    subjects = db.relationship("Subject", back_populates="track", cascade="all, delete-orphan")
    enrollments = db.relationship("UserEnrollment", back_populates="track", cascade="all, delete-orphan")


class UserEnrollment(db.Model):
    __tablename__ = "user_enrollments"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    track_id = db.Column(db.Integer, db.ForeignKey("tracks.id"), nullable=False, index=True)
    enrolled_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    trial_ends_at = db.Column(db.DateTime, nullable=False)
    plan_type = db.Column(db.String(30), nullable=False, default="FREE_TRIAL")
    subscription_status = db.Column(db.String(20), nullable=False, default="TRIAL")
    subscription_expires_at = db.Column(db.DateTime)
    selected_subject_ids = db.Column(db.JSON, nullable=False, default=list)
    user = db.relationship("User", back_populates="enrollments")
    track = db.relationship("Track", back_populates="enrollments")
    selected_subjects = db.relationship("Subject", secondary=enrollment_subjects)

    __table_args__ = (
        db.UniqueConstraint("user_id", "track_id", name="uq_user_track_enrollment"),
    )

    @property
    def is_active(self):
        now = datetime.now(timezone.utc)
        if self.subscription_status == "ACTIVE" and (
            self.subscription_expires_at is None or
            (self.subscription_expires_at.replace(tzinfo=timezone.utc) if self.subscription_expires_at.tzinfo is None else self.subscription_expires_at) > now
        ):
            return True
        expiry = self.trial_ends_at
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        return self.subscription_status in {"TRIAL", "FREE_TRIAL"} and now <= expiry

    @property
    def trial_days_remaining(self):
        if self.subscription_status == "ACTIVE":
            return None
        expiry = self.trial_ends_at
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        return max(0, ceil((expiry - datetime.now(timezone.utc)).total_seconds() / 86400))


class Subject(db.Model):
    __tablename__ = "subjects"

    id = db.Column(db.Integer, primary_key=True)
    track_id = db.Column(db.Integer, db.ForeignKey("tracks.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    slug = db.Column(db.String(140), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    image_url = db.Column(db.String(500), nullable=False, default="", server_default="")
    icon_class = db.Column(db.String(80), nullable=False, default="bi-journal-text", server_default="bi-journal-text")
    supports_live_tutoring = db.Column(db.Boolean, nullable=False, default=True)
    track = db.relationship("Track", back_populates="subjects")
    modules = db.relationship("Module", back_populates="subject", cascade="all, delete-orphan", order_by="Module.position")
    interested_users = db.relationship("User", secondary=user_interests, back_populates="interests")
    live_sessions = db.relationship("LiveSession", back_populates="subject", cascade="all, delete-orphan")


class Module(db.Model):
    __tablename__ = "modules"

    id = db.Column(db.Integer, primary_key=True)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id"), nullable=False, index=True)
    title = db.Column(db.String(180), nullable=False)
    position = db.Column(db.Integer, nullable=False, default=1)
    subject = db.relationship("Subject", back_populates="modules")
    lessons = db.relationship("Lesson", back_populates="module", cascade="all, delete-orphan", order_by="Lesson.position")
    topics = db.relationship("Topic", back_populates="module", cascade="all, delete-orphan", order_by="Topic.position")


class Topic(db.Model):
    __tablename__ = "topics"

    id = db.Column(db.Integer, primary_key=True)
    module_id = db.Column(db.Integer, db.ForeignKey("modules.id"), nullable=False, index=True)
    title = db.Column(db.String(180), nullable=False)
    position = db.Column(db.Integer, nullable=False, default=1)
    module = db.relationship("Module", back_populates="topics")
    lessons = db.relationship("Lesson", back_populates="topic", cascade="all, delete-orphan", order_by="Lesson.order_index")


class Lesson(db.Model):
    __tablename__ = "lessons"

    id = db.Column(db.Integer, primary_key=True)
    module_id = db.Column(db.Integer, db.ForeignKey("modules.id"), nullable=False, index=True)
    title = db.Column(db.String(180), nullable=False)
    slug = db.Column(db.String(200), nullable=False)
    position = db.Column(db.Integer, nullable=False, default=1)
    topic_id = db.Column(db.Integer, db.ForeignKey("topics.id"), nullable=True, index=True)
    order_index = db.Column(db.Integer, nullable=False, default=1)
    hero_banner_image = db.Column(db.String(500))
    html_content = db.Column(db.Text)
    estimated_duration_minutes = db.Column(db.Integer, nullable=False, default=15, server_default="15")
    content = db.Column(db.Text, nullable=False, default="")
    video_url = db.Column(db.String(500))
    notes_url = db.Column(db.String(500))
    pdf_resource_url = db.Column(db.String(500))
    diagram_url = db.Column(db.String(500))
    diagram_image_url = db.Column(db.String(500))
    audio_url = db.Column(db.String(500))
    quiz_question = db.Column(db.String(500))
    quiz_options = db.Column(db.Text)
    quiz_answer = db.Column(db.String(300))
    module = db.relationship("Module", back_populates="lessons")
    topic = db.relationship("Topic", back_populates="lessons")
    completed_by = db.relationship("User", secondary=lesson_completions, back_populates="completed_lessons")

    @property
    def subject(self):
        return self.module.subject


class LiveSession(db.Model):
    __tablename__ = "live_sessions"

    id = db.Column(db.Integer, primary_key=True)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id"), nullable=False, index=True)
    title = db.Column(db.String(180), nullable=False)
    starts_at = db.Column(db.DateTime, nullable=False)
    tutor_name = db.Column(db.String(120), nullable=False)
    meeting_url = db.Column(db.String(500), nullable=False)
    subject = db.relationship("Subject", back_populates="live_sessions")


class MediaAsset(db.Model):
    __tablename__ = "media_assets"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    category = db.Column(db.String(40), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    uploaded_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
