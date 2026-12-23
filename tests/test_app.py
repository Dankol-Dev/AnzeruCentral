import unittest
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from app import create_app
from extensions import db
from forms import normalize_regional_phone
from models import Lesson, MediaAsset, Module, Subject, Topic, Track, User, UserEnrollment


class AnzeruAppTests(unittest.TestCase):
    def setUp(self):
        self.upload_directory = TemporaryDirectory()
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test-key",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "WTF_CSRF_ENABLED": False,
            "UPLOAD_FOLDER": self.upload_directory.name,
            "CONTACT_EMAIL": "anzerucentralmw@gmail.com",
        })
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

        track = Track(name="Secondary School", slug="secondary-school", supports_live_tutoring=True)
        subject = Subject(
            name="Physics & Chemistry",
            slug="physics-chemistry",
            track=track,
            description="This card description must not be shown.",
            image_url="https://images.unsplash.com/photo-example",
            icon_class="bi-atom",
        )
        module = Module(title="Physics", subject=subject, position=1)
        db.session.add_all([track, subject, module])
        db.session.flush()
        self.subject_id = subject.id
        self.track_id = track.id
        self.lesson_ids = []
        for position in range(1, 4):
            lesson = Lesson(
                module=module,
                title=f"Lesson {position}",
                slug=f"lesson-{position}",
                position=position,
                estimated_duration_minutes=position * 10 + 5,
                content="<p>Lesson content</p>",
            )
            db.session.add(lesson)
            db.session.flush()
            self.lesson_ids.append(lesson.id)
        self.student = User(
            name="Test Learner",
            email="learner@example.com",
            trial_ends_at=datetime.now(timezone.utc) - timedelta(days=1),
            interests=[subject],
        )
        self.student.set_password("test-password")
        db.session.add(self.student)
        db.session.flush()
        self.student.enrollments.append(UserEnrollment(
            track=track,
            enrolled_at=datetime.now(timezone.utc),
            trial_ends_at=self.student.trial_ends_at,
            plan_type="FREE_TRIAL",
            subscription_status="TRIAL",
            selected_subject_ids=[subject.id],
            selected_subjects=[subject],
        ))
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()
        self.upload_directory.cleanup()

    def test_expired_trial_keeps_first_two_lessons_and_gates_the_rest(self):
        self.client.post("/login", data={"identifier": "learner@example.com", "password": "test-password"})

        first = self.client.get(f"/learn/physics-chemistry/lesson/{self.lesson_ids[0]}")
        second = self.client.get(f"/learn/physics-chemistry/lesson/{self.lesson_ids[1]}")
        third = self.client.get(f"/learn/physics-chemistry/lesson/{self.lesson_ids[2]}")

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(third.status_code, 402)
        self.assertIn(b"free trial has ended", third.data.lower())
        self.assertIn(b"/subscribe?track=", third.data)

    def test_homepage_renders_seeded_track_navigation(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Secondary School", response.data)
        self.assertIn(b'class="navbar-brand fw-bold d-flex align-items-center gap-2" href="/"', response.data)

    def test_authenticated_home_routes_by_enrollment_and_preserves_session(self):
        self.client.post("/login", data={
            "identifier": "learner@example.com",
            "password": "test-password",
        })

        dashboard = self.client.get("/dashboard")
        self.assertIn(b'href="/home"', dashboard.data)
        root_response = self.client.get("/")
        self.assertEqual(root_response.status_code, 302)
        self.assertEqual(root_response.headers["Location"], "/home")
        home_response = self.client.get("/home")
        self.assertEqual(home_response.status_code, 302)
        self.assertEqual(home_response.headers["Location"], "/tracks/secondary-school")
        self.assertEqual(self.client.get("/profile").status_code, 200)

        second_track = Track(name="Computer Skills", slug="computer-skills")
        db.session.add(second_track)
        db.session.flush()
        db.session.add(UserEnrollment(
            user_id=self.student.id,
            track_id=second_track.id,
            enrolled_at=datetime.now(timezone.utc),
            trial_ends_at=User.trial_expiry(),
        ))
        db.session.commit()
        multiple_sections = self.client.get("/home")
        self.assertEqual(multiple_sections.status_code, 302)
        self.assertEqual(multiple_sections.headers["Location"], "/dashboard")

    def test_base_loads_source_sans_and_coursera_grid_classes(self):
        response = self.client.get("/")
        page = response.get_data(as_text=True)
        self.assertIn("fonts.googleapis.com", page)
        self.assertIn("family=Source+Sans+3", page)
        self.assertIn("coursera-grid-featured", page)
        for favicon in (
            "favicon.ico",
            "favicon-32x32.png",
            "favicon-16x16.png",
            "apple-touch-icon.png",
            "site.webmanifest",
        ):
            self.assertIn(f"/static/images/favicon_io/{favicon}", page)
        manifest = self.client.get("/static/images/favicon_io/site.webmanifest")
        try:
            self.assertEqual(manifest.status_code, 200)
            self.assertIn(b'"name": "Anzeru Central"', manifest.data)
        finally:
            manifest.close()

    def test_track_cards_hide_descriptions_and_use_large_banners(self):
        response = self.client.get("/")
        page = response.get_data(as_text=True)
        for description in (
            "Build confidence in JCE and MSCE subjects",
            "Gain useful digital, creative and technical skills",
            "Explore Malawi's languages",
        ):
            self.assertNotIn(description, page)
        self.assertIn("track-card-banner", page)
        self.assertIn("Explore", page)

    def test_landing_page_displays_three_subscription_prices(self):
        response = self.client.get("/")
        page = response.get_data(as_text=True)
        self.assertIn("Choose your plan", page)
        self.assertIn("Free Starter", page)
        self.assertIn("Anzeru Pro", page)
        self.assertIn("Pro + Live Tutoring", page)
        self.assertIn("MK 4,000", page)
        self.assertIn("MK 10,000", page)
        self.assertIn("/login?next=", page)

    def test_internal_routes_redirect_unauthenticated_users_to_login(self):
        for path in (
            "/dashboard",
            "/tracks/secondary-school",
            "/search?q=physics",
            "/subscribe",
            "/upgrade",
            "/learn/physics-chemistry",
            "/learn/physics-chemistry/lesson/1",
            "/profile",
            "/admin/",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertIn("/login?next=", response.headers["Location"])

    def test_login_redirects_to_safe_next_destination(self):
        response = self.client.post("/login?next=/tracks/secondary-school", data={
            "identifier": "learner@example.com",
            "password": "test-password",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/tracks/secondary-school")
        self.client.post("/logout")

    def test_login_rejects_external_next_destination(self):
        response = self.client.post("/login?next=https://example.com", data={
            "identifier": "learner@example.com",
            "password": "test-password",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")
        self.client.post("/logout")

        backslash_response = self.client.post("/login?next=/%5C%5Cexample.com", data={
            "identifier": "learner@example.com",
            "password": "test-password",
        })
        self.assertEqual(backslash_response.status_code, 302)
        self.assertEqual(backslash_response.headers["Location"], "/dashboard")

    def test_homepage_hero_has_no_preview_card_and_centers_content(self):
        response = self.client.get("/")
        page = response.get_data(as_text=True)
        self.assertIn('col-lg-8 text-center mx-auto', page)
        self.assertIn('justify-content-center', page)
        self.assertNotIn('hero-card', page)
        self.assertNotIn('LEARNING', page)
        self.assertNotIn('Study at your pace', page)

    def test_subscription_page_renders_tiers_billing_toggle_and_checkout_methods(self):
        self.client.post("/login", data={
            "identifier": "learner@example.com",
            "password": "test-password",
        })
        response = self.client.get("/subscribe")
        self.assertEqual(response.status_code, 200)
        for expected in (
            b"Free Starter",
            b"Anzeru Pro",
            b"Pro + Live Tutoring",
            b"MK 4,000",
            b"MK 10,000",
            b"Coming soon",
            b"billing-termly",
            b"Most Popular",
            b"Airtel Money",
            b"TNM Mpamba",
            b"MTN / M-Pesa",
            b"Mukuru",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, response.data)
        legacy_upgrade = self.client.get("/upgrade")
        self.assertEqual(legacy_upgrade.status_code, 302)

    def test_subscription_checkout_prefills_registered_phone(self):
        self.student.phone_country_code = "+260"
        self.student.phone_number = "+260971234567"
        db.session.commit()
        self.client.post("/login", data={
            "identifier": "learner@example.com",
            "password": "test-password",
        })

        response = self.client.get("/subscribe")
        self.assertIn(b'value="+260971234567"', response.data)

    def test_footer_shows_email_and_disabled_contact_placeholders(self):
        response = self.client.get("/")
        self.assertIn(b'href="mailto:anzerucentralmw@gmail.com"', response.data)
        self.assertIn(b"WhatsApp channel", response.data)
        self.assertIn(b"Facebook page", response.data)
        self.assertIn(b"Telegram", response.data)
        self.assertIn(b"Call +253", response.data)
        self.assertEqual(response.data.count(b"Link coming soon"), 3)

    def test_subject_cards_use_subject_visuals_and_lazy_images(self):
        self.client.post("/login", data={"identifier": "learner@example.com", "password": "test-password"})
        response = self.client.get("/tracks/secondary-school")

        self.assertEqual(response.status_code, 200)
        card = response.get_data(as_text=True).split('<a class="subject-card', 1)[1].split("</a>", 1)[0]
        self.assertIn('class="subject-card-img subject-card-img-secondary-school"', card)
        self.assertIn("bi-atom", card)
        self.assertIn('loading="lazy"', card)
        self.assertIn("1h 15m", card)
        self.assertIn("3 lessons", card)
        self.assertIn("Self-paced", card)
        self.assertIn(">Live<", card)
        self.assertNotIn("subject-card-badge", card)
        self.assertNotIn("Secondary School", card)
        self.assertNotIn("This card description must not be shown.", card)
        self.assertNotIn("View course", card)
        self.assertNotIn("Open course", card)

    def test_netacad_workspace_and_topic_hierarchy_render(self):
        topic = Topic(module_id=self.student.interests[0].modules[0].id, title="1.1 Forces", position=1)
        db.session.add(topic)
        db.session.flush()
        lesson = Lesson.query.filter_by(id=self.lesson_ids[0]).first()
        lesson.topic_id = topic.id
        lesson.order_index = 1
        lesson.hero_banner_image = "/static/uploads/topic-hero.jpg"
        lesson.html_content = "<h2>Overview</h2><p>Study motion carefully.</p>"
        db.session.commit()

        self.client.post("/login", data={"identifier": "learner@example.com", "password": "test-password"})
        response = self.client.get(f"/learn/{lesson.subject.slug}")
        page = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("netacad-workspace", page)
        self.assertIn("Course Outline", page)
        self.assertIn("Search course outline", page)
        self.assertIn("netacad-topic-hero", page)
        self.assertIn("Mark as Complete &amp; Continue", page)

    def test_registration_requires_one_section_and_starts_a_seven_day_trial(self):
        registration_page = self.client.get("/register")
        self.assertEqual(registration_page.status_code, 200)
        page = registration_page.get_data(as_text=True)
        self.assertIn('type="radio"', page)
        self.assertNotIn("Favorite subjects", page)

        registration_data = {
            "name": "New Learner",
            "email": "new@example.com",
            "password": "secure-password",
            "confirm_password": "secure-password",
        }
        missing_section = self.client.post("/register", data=registration_data)
        self.assertEqual(missing_section.status_code, 200)
        self.assertIn(b"Choose one education section.", missing_section.data)

        response = self.client.post("/register", data={
            **registration_data,
            "sections": str(self.track_id),
        })

        self.assertEqual(response.status_code, 302)
        learner = User.query.filter_by(email="new@example.com").one()
        self.assertEqual(learner.interests, [])
        self.assertEqual(len(learner.enrollments), 1)
        self.assertEqual(learner.enrollments[0].track_id, self.track_id)
        self.assertEqual(learner.enrollments[0].selected_subject_ids, [])
        self.assertGreaterEqual(learner.trial_days_remaining, 6)

    def test_phone_registration_normalizes_local_number_and_allows_phone_login(self):
        response = self.client.post("/register", data={
            "name": "Phone Learner",
            "email": "",
            "phone_country_code": "+265",
            "phone_number": "0991234567",
            "password": "secure-password",
            "confirm_password": "secure-password",
            "sections": str(self.track_id),
        })

        self.assertEqual(response.status_code, 302)
        learner = User.query.filter_by(phone_number="+265991234567").one()
        self.assertIsNone(learner.email)
        self.assertEqual(learner.phone_country_code, "+265")

        phone_client = self.app.test_client()
        login_response = phone_client.post("/login", data={
            "identifier": "0991234567",
            "phone_country_code": "+265",
            "password": "secure-password",
        })
        self.assertEqual(login_response.status_code, 302)
        self.assertEqual(login_response.headers["Location"], "/dashboard")

        phone_client.post("/logout")
        duplicate_response = phone_client.post("/register", data={
            "name": "Duplicate Phone",
            "email": "",
            "phone_country_code": "+265",
            "phone_number": "0991234567",
            "password": "secure-password",
            "confirm_password": "secure-password",
            "sections": str(self.track_id),
        })
        self.assertEqual(duplicate_response.status_code, 200)
        self.assertIn(b"An account with this mobile number already exists.", duplicate_response.data)

    def test_regional_phone_validation_and_contact_requirement(self):
        examples = (
            ("+265", "0991234567", "+265991234567"),
            ("+260", "0971234567", "+260971234567"),
            ("+27", "0821234567", "+27821234567"),
            ("+258", "0841234567", "+258841234567"),
        )
        for country_code, local_number, expected in examples:
            with self.subTest(country_code=country_code):
                self.assertEqual(normalize_regional_phone(country_code, local_number), expected)
        with self.assertRaises(ValueError):
            normalize_regional_phone("+265", "0701234567")

        response = self.client.post("/register", data={
            "name": "No Contact",
            "email": "",
            "phone_country_code": "+265",
            "phone_number": "",
            "password": "secure-password",
            "confirm_password": "secure-password",
            "sections": str(self.track_id),
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Enter an email address or mobile number.", response.data)

    def test_profile_updates_contact_interests_password_and_avatar(self):
        self.client.post("/login", data={
            "identifier": "learner@example.com",
            "password": "test-password",
        })
        image_bytes = b"\x89PNG\r\n\x1a\n" + b"test-image-data"
        response = self.client.post("/profile", data={
            "action": "profile",
            "name": "Updated Learner",
            "email": "",
            "phone_country_code": "+260",
            "phone_number": "0971234567",
            "bio": "Mzuzu",
            "interests": [str(self.subject_id)],
            "avatar": (BytesIO(image_bytes), "profile.png"),
        }, content_type="multipart/form-data")

        self.assertEqual(response.status_code, 302)
        learner = db.session.get(User, self.student.id)
        first_avatar_url = learner.avatar_url
        self.assertEqual(learner.name, "Updated Learner")
        self.assertIsNone(learner.email)
        self.assertEqual(learner.phone_number, "+260971234567")
        self.assertEqual(learner.bio, "Mzuzu")
        self.assertTrue(first_avatar_url.startswith("/static/uploads/avatars/user_"))
        first_avatar_path = Path(self.upload_directory.name) / "avatars" / Path(first_avatar_url).name
        self.assertTrue(first_avatar_path.is_file())

        replacement_response = self.client.post("/profile", data={
            "action": "profile",
            "name": "Updated Learner",
            "email": "",
            "phone_country_code": "+260",
            "phone_number": "0971234567",
            "bio": "Mzuzu",
            "interests": [str(self.subject_id)],
            "avatar": (BytesIO(b"\xff\xd8\xffreplacement-image"), "replacement.jpg"),
        }, content_type="multipart/form-data")
        self.assertEqual(replacement_response.status_code, 302)
        self.assertFalse(first_avatar_path.exists())
        replacement_avatar_url = learner.avatar_url
        self.assertNotEqual(first_avatar_url, replacement_avatar_url)

        password_response = self.client.post("/profile", data={
            "action": "password",
            "current_password": "test-password",
            "new_password": "new-secure-password",
            "confirm_new_password": "new-secure-password",
        })
        self.assertEqual(password_response.status_code, 302)
        self.assertTrue(learner.check_password("new-secure-password"))

        navbar_response = self.client.get("/dashboard")
        self.assertIn(b"user-avatar-image", navbar_response.data)
        self.assertIn(replacement_avatar_url.encode(), navbar_response.data)
        self.assertIn(b"/profile", navbar_response.data)

    def test_profile_rejects_avatars_over_two_megabytes(self):
        self.client.post("/login", data={
            "identifier": "learner@example.com",
            "password": "test-password",
        })
        response = self.client.post("/profile", data={
            "action": "profile",
            "name": self.student.name,
            "email": self.student.email,
            "phone_country_code": "+265",
            "phone_number": "",
            "bio": "",
            "interests": [str(self.subject_id)],
            "avatar": (BytesIO(b"\x89PNG\r\n\x1a\n" + b"x" * (2 * 1024 * 1024)), "large.png"),
        }, content_type="multipart/form-data")
        request_stream = response.request.environ["wsgi.input"]
        try:
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Profile pictures must be no larger than 2 MB.", response.data)
        finally:
            response.close()
            request_stream.close()

    def test_admin_pages_render_for_an_administrator(self):
        second_track = Track(name="Computer Skills", slug="computer-skills", supports_live_tutoring=False)
        second_subject = Subject(
            name="Digital Literacy",
            slug="digital-literacy",
            track=second_track,
        )
        second_module = Module(subject=second_subject, title="Getting Started", position=1)
        db.session.add(Lesson(
            module=second_module,
            title="Computer Basics",
            slug="computer-basics",
            position=1,
            content="",
        ))
        db.session.add(second_track)

        admin = User(
            name="Admin User",
            email="admin@example.com",
            role="admin",
            subscription_status="ACTIVE",
            trial_ends_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        admin.set_password("admin-password")
        db.session.add(admin)
        db.session.commit()
        login_response = self.client.post("/login", data={
            "identifier": "admin@example.com",
            "password": "admin-password",
            "next": "/dashboard",
        })
        self.assertEqual(login_response.status_code, 302)
        self.assertEqual(login_response.headers["Location"], "/admin/")

        admin_page = self.client.get("/admin/")
        self.assertIn(b'class="navbar-brand fw-bold d-flex align-items-center gap-2" href="/admin/"', admin_page.data)
        self.assertIn(b"Admin dashboard", admin_page.data)
        self.assertNotIn(b"My dashboard", admin_page.data)
        self.assertNotIn(b'placeholder="Find a subject..."', admin_page.data)
        self.assertEqual(self.client.get("/home").headers["Location"], "/admin/")
        root_response = self.client.get("/")
        self.assertEqual(root_response.headers["Location"], "/home")
        for path in (
            "/dashboard",
            "/tracks/secondary-school",
            "/search?q=physics",
            "/subscribe",
            "/upgrade",
            "/learn/physics-chemistry",
            "/profile",
            "/register",
        ):
            with self.subTest(admin_path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.headers["Location"], "/admin/")

        for path in (
            "/admin/",
            "/admin/curriculum",
            "/admin/content/tracks",
            "/admin/content/subjects",
            "/admin/content/modules",
            "/admin/content/lessons",
            "/admin/content/lessons/1",
            "/admin/sessions",
            "/admin/uploads",
            "/admin/students",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

        expected_category_counts = {
            "tracks": 1,
            "subjects": 2,
            "modules": 2,
            "lessons": 2,
        }
        expected_category_names = {
            "tracks": ["Education sections"],
            "subjects": ["Secondary School", "Computer Skills"],
            "modules": ["Physics &amp; Chemistry", "Digital Literacy"],
            "lessons": ["Physics", "Getting Started"],
        }
        for kind, expected_count in expected_category_counts.items():
            page = self.client.get(f"/admin/content/{kind}").get_data(as_text=True)
            with self.subTest(kind=kind):
                self.assertEqual(page.count("admin-content-category"), expected_count)
                for category_name in expected_category_names[kind]:
                    self.assertIn(category_name, page)

        db.session.add_all([
            MediaAsset(title="Physics introduction", category="videos", filename="physics-intro.mp4"),
            MediaAsset(title="Chemistry revision", category="videos", filename="chemistry-revision.mp4"),
        ])
        db.session.commit()
        videos_page = self.client.get("/admin/uploads").get_data(as_text=True)
        self.assertIn('class="media-tile"', videos_page)
        self.assertIn("Physics introduction", videos_page)
        self.assertIn("Chemistry revision", videos_page)
        self.assertIn("Open in this tab", videos_page)
        self.assertNotIn('target="_blank"', videos_page)

        lesson = db.session.get(Lesson, self.lesson_ids[0])
        response = self.client.post(f"/admin/content/lessons/{lesson.id}", data={
            "name": lesson.title,
            "slug": lesson.slug,
            "parent_id": str(lesson.module_id),
            "position": str(lesson.position),
            "estimated_duration_minutes": "40",
            "content": lesson.content,
            "video_url": "",
            "notes_url": "",
            "diagram_url": "",
            "audio_url": "",
            "quiz_question": "",
            "quiz_answer": "",
        })
        self.assertEqual(response.status_code, 302)
        db.session.refresh(lesson)
        self.assertEqual(lesson.estimated_duration_minutes, 40)

    def test_local_language_course_does_not_render_live_tutoring_controls(self):
        language_track = Track(
            name="Malawian Local Languages",
            slug="local-languages",
            supports_live_tutoring=False,
        )
        language_subject = Subject(
            name="Chichewa",
            slug="chichewa",
            track=language_track,
            supports_live_tutoring=False,
        )
        module = Module(title="Greetings", subject=language_subject, position=1)
        lesson = Lesson(module=module, title="Hello", slug="hello", position=1, content="<p>Moni.</p>")
        db.session.add_all([language_track, language_subject, module, lesson])
        db.session.commit()
        self.student.enrollments.append(UserEnrollment(
            track=language_track,
            enrolled_at=datetime.now(timezone.utc),
            trial_ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            plan_type="FREE_TRIAL",
            subscription_status="TRIAL",
            selected_subject_ids=[language_subject.id],
            selected_subjects=[language_subject],
        ))
        db.session.commit()
        self.client.post("/login", data={"identifier": "learner@example.com", "password": "test-password"})
        cards_response = self.client.get("/tracks/local-languages")
        card = cards_response.get_data(as_text=True).split('<a class="subject-card', 1)[1].split("</a>", 1)[0]
        self.assertIn("Self-paced", card)
        self.assertNotIn(">Live<", card)
        self.client.post("/login", data={"identifier": "learner@example.com", "password": "test-password"})

        response = self.client.get(f"/learn/chichewa/lesson/{lesson.id}")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"Live tutoring", response.data)
        self.assertNotIn(b"Book 1-on-1", response.data)


if __name__ == "__main__":
    unittest.main()
