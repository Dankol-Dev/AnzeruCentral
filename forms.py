import re

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateTimeLocalField,
    FileField,
    IntegerField,
    PasswordField,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Email, EqualTo, Length, NumberRange, Optional

PHONE_COUNTRY_RULES = {
    "+265": ("Malawi", ("99", "88", "31")),
    "+260": ("Zambia", ("97", "96", "95")),
    "+27": ("South Africa", ("7", "8", "6")),
    "+258": ("Mozambique", ("84", "82", "86", "87")),
}
PHONE_COUNTRY_CHOICES = [
    ("+265", "🇲🇼 Malawi (+265)"),
    ("+260", "🇿🇲 Zambia (+260)"),
    ("+27", "🇿🇦 South Africa (+27)"),
    ("+258", "🇲🇿 Mozambique (+258)"),
]


def normalize_regional_phone(country_code, value):
    country = PHONE_COUNTRY_RULES.get(country_code)
    if country is None:
        raise ValueError("Select a supported country code.")
    if not value or not value.strip():
        raise ValueError("Enter a mobile number.")

    digits = re.sub(r"\D", "", value)
    country_digits = country_code[1:]
    if value.strip().startswith("+"):
        if not digits.startswith(country_digits):
            raise ValueError("The number's country code does not match the selection.")
        digits = digits[len(country_digits):]
    else:
        digits = digits.lstrip("0")
        if len(digits) > 9 and digits.startswith(country_digits):
            digits = digits[len(country_digits):]

    digits = digits.lstrip("0")
    if len(digits) != 9 or not digits.startswith(country[1]):
        prefixes = ", ".join(country[1])
        raise ValueError(f"Enter a valid 9-digit {country[0]} number (prefixes: {prefixes}).")
    return f"{country_code}{digits}"


def _validate_contact(form, valid):
    email = (form.email.data or "").strip()
    phone = (form.phone_number.data or "").strip()
    if not email and not phone:
        form.email.errors.append("Enter an email address or mobile number.")
        valid = False
    if phone:
        try:
            normalize_regional_phone(form.phone_country_code.data, phone)
        except ValueError as error:
            form.phone_number.errors.append(str(error))
            valid = False
    return valid


class RegisterForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired(), Length(max=120)])
    email = StringField("Email address", validators=[Optional(), Email(), Length(max=120)])
    phone_country_code = SelectField(
        "Country code", choices=PHONE_COUNTRY_CHOICES, default="+265", validators=[DataRequired()]
    )
    phone_number = StringField("Mobile phone number", validators=[Optional(), Length(max=40)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8)])
    confirm_password = PasswordField(
        "Confirm password", validators=[DataRequired(), EqualTo("password", message="Passwords must match.")]
    )
    interests = SelectMultipleField("Choose subjects", coerce=int, validators=[DataRequired(message="Choose at least one subject.")])
    submit = SubmitField("Create free account")

    def validate(self, extra_validators=None):
        return _validate_contact(self, super().validate(extra_validators))


class LoginForm(FlaskForm):
    identifier = StringField("Email or mobile number", validators=[DataRequired(), Length(max=254)])
    phone_country_code = SelectField(
        "Country code", choices=PHONE_COUNTRY_CHOICES, default="+265", validators=[DataRequired()]
    )
    password = PasswordField("Password", validators=[DataRequired()])
    submit = SubmitField("Log in")


class ProfileForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired(), Length(max=120)])
    email = StringField("Email address", validators=[Optional(), Email(), Length(max=120)])
    phone_country_code = SelectField(
        "Country code", choices=PHONE_COUNTRY_CHOICES, default="+265", validators=[DataRequired()]
    )
    phone_number = StringField("Mobile phone number", validators=[Optional(), Length(max=40)])
    bio = StringField("School or city", validators=[Optional(), Length(max=150)])
    interests = SelectMultipleField(
        "Learning interests", coerce=int, validators=[DataRequired(message="Choose at least one subject.")]
    )
    avatar = FileField("Profile picture")
    submit = SubmitField("Save profile")

    def validate(self, extra_validators=None):
        return _validate_contact(self, super().validate(extra_validators))


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current password", validators=[DataRequired()])
    new_password = PasswordField("New password", validators=[DataRequired(), Length(min=8)])
    confirm_new_password = PasswordField(
        "Confirm new password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords must match.")],
    )
    submit = SubmitField("Update password")


class ContentForm(FlaskForm):
    name = StringField("Name / title", validators=[DataRequired(), Length(max=180)])
    slug = StringField("URL slug", validators=[Optional(), Length(max=200)])
    parent_id = SelectField("Parent", coerce=int, validators=[Optional()])
    description = TextAreaField("Description", validators=[Optional()])
    image_url = StringField("Thumbnail image URL", validators=[Optional(), Length(max=500)])
    icon_class = StringField("Bootstrap icon class", validators=[Optional(), Length(max=80)])
    content = TextAreaField("Lesson content (HTML)", validators=[Optional()])
    video_url = StringField("Video embed URL", validators=[Optional(), Length(max=500)])
    notes_url = StringField("Notes file URL", validators=[Optional(), Length(max=500)])
    diagram_url = StringField("Diagram image URL", validators=[Optional(), Length(max=500)])
    audio_url = StringField("Audio clip URL", validators=[Optional(), Length(max=500)])
    quiz_question = StringField("Quick quiz question", validators=[Optional(), Length(max=500)])
    quiz_answer = StringField("Quick quiz answer", validators=[Optional(), Length(max=300)])
    position = IntegerField("Position", default=1, validators=[Optional()])
    estimated_duration_minutes = IntegerField(
        "Estimated duration (minutes)",
        default=15,
        validators=[Optional(), NumberRange(min=1, max=600)],
    )
    supports_live_tutoring = BooleanField("Supports live tutoring")
    submit = SubmitField("Save")


class LiveSessionForm(FlaskForm):
    subject_id = SelectField("Subject", coerce=int, validators=[DataRequired()])
    title = StringField("Class title", validators=[DataRequired(), Length(max=180)])
    starts_at = DateTimeLocalField("Date and time", format="%Y-%m-%dT%H:%M", validators=[DataRequired()])
    tutor_name = StringField("Tutor", validators=[DataRequired(), Length(max=120)])
    meeting_url = StringField("Meeting link", validators=[DataRequired(), Length(max=500)])
    submit = SubmitField("Add class")


class UploadForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(max=180)])
    category = SelectField(
        "Media type",
        choices=[("notes", "Books & revision notes"), ("diagrams", "Diagrams & infographics"), ("videos", "Videos"), ("audio", "Audio clips")],
        validators=[DataRequired()],
    )
    file = FileField("File", validators=[DataRequired()])
    submit = SubmitField("Upload")


class SubscriptionForm(FlaskForm):
    user_id = SelectField("Student", coerce=int, validators=[DataRequired()])
    days = IntegerField("Extend by (days)", default=30, validators=[DataRequired()])
    submit = SubmitField("Activate / extend")
