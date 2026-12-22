import os
import secrets
from datetime import datetime, timedelta, timezone

os.environ.setdefault("SECRET_KEY", "seed-only-" + secrets.token_hex(32))

from app import app
from extensions import db
from models import Lesson, LiveSession, Module, Subject, Topic, Track, User
from sqlalchemy import inspect, text

IMAGE_ROOT = "https://images.unsplash.com/"
IMAGE_PARAMS = "?auto=format&fit=crop&w=900&q=72"

SUBJECT_VISUALS = {
    "english-secondary": ("photo-1455390582262-044cdead277a", "bi-book-half"),
    "mathematics": ("photo-1635070041078-e363dbe005cb", "bi-calculator"),
    "physics-chemistry": ("photo-1532094349884-543bc11b234d", "bi-atom"),
    "biology": ("photo-1579154204601-01588f351e67", "bi-heart-pulse"),
    "geography": ("photo-1614730321146-b6fa6a46bcb4", "bi-globe-africa"),
    "basic-computer-skills": ("photo-1498050108023-c5249f4df085", "bi-laptop"),
    "programming": ("photo-1515879218367-8466d910aaa4", "bi-code-slash"),
    "phone-flashing": ("photo-1518770660439-4636190af475", "bi-phone-flip"),
    "photo-editing": ("photo-1516035069371-29a1b244cc32", "bi-image"),
    "video-editing": ("photo-1574717024653-61fd2cf4d44d", "bi-film"),
    "account-boosting": ("photo-1460925895917-afdab827c52f", "bi-graph-up-arrow"),
    "content-creation": ("photo-1598488035139-bdbb2231ce04", "bi-camera-reels"),
    "chichewa": ("photo-1511632765486-a01980e01a18", "bi-chat-quote"),
    "lhomwe": ("photo-1529156069898-49953e39b3ac", "bi-translate"),
    "sena": ("photo-1517486808906-6ca8b3f04846", "bi-mic"),
    "yao": ("photo-1517245386807-bb43f82c33c4", "bi-journal-text"),
    "tumbuka": ("photo-1527529482837-4698179dc6ce", "bi-chat-dots"),
    "english-local": ("photo-1524178232363-1fb2b075b655", "bi-chat-left-text"),
}


def ensure_subject_visual_columns():
    existing_columns = {column["name"] for column in inspect(db.engine).get_columns("subjects")}
    if "image_url" not in existing_columns:
        db.session.execute(text(
            "ALTER TABLE subjects ADD COLUMN image_url VARCHAR(500) NOT NULL DEFAULT ''"
        ))
    if "icon_class" not in existing_columns:
        db.session.execute(text(
            "ALTER TABLE subjects ADD COLUMN icon_class VARCHAR(80) NOT NULL DEFAULT 'bi-journal-text'"
        ))
    db.session.commit()


def ensure_lesson_duration_column():
    existing_columns = {column["name"] for column in inspect(db.engine).get_columns("lessons")}
    if "estimated_duration_minutes" not in existing_columns:
        db.session.execute(text(
            "ALTER TABLE lessons ADD COLUMN estimated_duration_minutes INTEGER NOT NULL DEFAULT 15"
        ))
        db.session.commit()


def ensure_track_pricing_columns():
    track_columns = {column["name"] for column in inspect(db.engine).get_columns("tracks")}
    additions = {
        "monthly_price_self_paced": "INTEGER",
        "monthly_price_live": "INTEGER",
        "currency": "VARCHAR(10) NOT NULL DEFAULT 'MK'",
    }
    for name, column_type in additions.items():
        if name not in track_columns:
            db.session.execute(text(f"ALTER TABLE tracks ADD COLUMN {name} {column_type}"))
    db.session.commit()


def ensure_netacad_lesson_columns():
    lesson_columns = {column["name"] for column in inspect(db.engine).get_columns("lessons")}
    additions = {
        "topic_id": "INTEGER",
        "order_index": "INTEGER NOT NULL DEFAULT 1",
        "hero_banner_image": "VARCHAR(500)",
        "html_content": "TEXT",
        "pdf_resource_url": "VARCHAR(500)",
        "diagram_image_url": "VARCHAR(500)",
    }
    for name, column_type in additions.items():
        if name not in lesson_columns:
            db.session.execute(text(f"ALTER TABLE lessons ADD COLUMN {name} {column_type}"))
    db.session.commit()


def ensure_netacad_topics():
    for subject in Subject.query.all():
        for module_index, module in enumerate(subject.modules, start=1):
            if not module.topics:
                topic_title = f"{module_index}.1 {module.title}"
                topic = Topic(module=module, title=topic_title, position=1)
                db.session.add(topic)
                db.session.flush()
                for lesson_index, lesson in enumerate(module.lessons, start=1):
                    lesson.topic_id = topic.id
                    lesson.order_index = lesson_index
            else:
                for topic_index, topic in enumerate(module.topics, start=1):
                    for lesson_index, lesson in enumerate(topic.lessons, start=1):
                        lesson.order_index = lesson_index
    db.session.commit()


def _rebuild_sqlite_users_table(existing_columns):
    connection = db.engine.raw_connection()
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys = OFF")
    connection.commit()
    try:
        cursor.execute("BEGIN")
        cursor.execute("""
            CREATE TABLE users_identity_upgrade (
                id INTEGER NOT NULL PRIMARY KEY,
                name VARCHAR(120) NOT NULL,
                email VARCHAR(120),
                password_hash VARCHAR(256) NOT NULL,
                role VARCHAR(20) NOT NULL,
                subscription_status VARCHAR(20) NOT NULL,
                trial_ends_at DATETIME NOT NULL,
                subscription_ends_at DATETIME,
                phone_country_code VARCHAR(6),
                phone_number VARCHAR(20),
                avatar_url VARCHAR(255),
                bio VARCHAR(150)
            )
        """)
        fields = (
            "id", "name", "email", "password_hash", "role", "subscription_status",
            "trial_ends_at", "subscription_ends_at", "phone_country_code",
            "phone_number", "avatar_url", "bio",
        )
        selected_fields = ", ".join(field if field in existing_columns else "NULL" for field in fields)
        inserted_fields = ", ".join(fields)
        cursor.execute(
            f"INSERT INTO users_identity_upgrade ({inserted_fields}) "
            f"SELECT {selected_fields} FROM users"
        )
        cursor.execute("DROP TABLE users")
        cursor.execute("ALTER TABLE users_identity_upgrade RENAME TO users")
        cursor.execute("CREATE UNIQUE INDEX ix_users_email ON users (email)")
        cursor.execute("CREATE UNIQUE INDEX ix_users_phone_number ON users (phone_number)")
        cursor.execute("PRAGMA foreign_key_check")
        violations = cursor.fetchall()
        if violations:
            raise RuntimeError(f"User identity migration found foreign-key violations: {violations}")
        connection.commit()
    finally:
        connection.rollback()
        cursor.execute("PRAGMA foreign_keys = ON")
        connection.commit()
        cursor.close()
        connection.close()


def ensure_user_identity_columns():
    columns = {column["name"]: column for column in inspect(db.engine).get_columns("users")}
    if not columns:
        return

    email_column = columns.get("email")
    if email_column and not email_column["nullable"]:
        dialect = db.engine.dialect.name
        if dialect == "sqlite":
            _rebuild_sqlite_users_table(set(columns))
        elif dialect == "postgresql":
            db.session.execute(text(
                "ALTER TABLE users ALTER COLUMN email TYPE VARCHAR(120), "
                "ALTER COLUMN email DROP NOT NULL"
            ))
        elif dialect == "mysql":
            db.session.execute(text("ALTER TABLE users MODIFY email VARCHAR(120) NULL"))
        else:
            raise RuntimeError(f"User identity migration is unsupported for database dialect: {dialect}")
        db.session.commit()

    columns = {column["name"] for column in inspect(db.engine).get_columns("users")}
    new_columns = {
        "phone_country_code": "VARCHAR(6)",
        "phone_number": "VARCHAR(20)",
        "avatar_url": "VARCHAR(255)",
        "bio": "VARCHAR(150)",
    }
    for name, column_type in new_columns.items():
        if name not in columns:
            db.session.execute(text(f"ALTER TABLE users ADD COLUMN {name} {column_type}"))

    indexes = {index["name"] for index in inspect(db.engine).get_indexes("users")}
    if "ix_users_email" not in indexes:
        db.session.execute(text("CREATE UNIQUE INDEX ix_users_email ON users (email)"))
    if "ix_users_phone_number" not in indexes:
        db.session.execute(text("CREATE UNIQUE INDEX ix_users_phone_number ON users (phone_number)"))
    db.session.commit()


CURRICULUM = [
    {
        "name": "Secondary School",
        "slug": "secondary-school",
        "icon": "bi-mortarboard",
        "description": "Build confidence in JCE and MSCE subjects with syllabus-focused explanations, practice and tutoring.",
        "live": True,
        "subjects": [
            ("English", "english-secondary", "Strengthen grammar, comprehension, writing and examination technique.", True),
            ("Mathematics", "mathematics", "Understand core concepts and practise problem-solving for JCE and MSCE.", True),
            ("Physics & Chemistry", "physics-chemistry", "Explore physical science concepts with worked examples and exam tips.", True),
            ("Biology", "biology", "Study living systems, human biology, ecology and practical science.", True),
            ("Geography", "geography", "Learn physical and human geography through local examples and map skills.", True),
        ],
    },
    {
        "name": "Computer Skills",
        "slug": "computer-skills",
        "icon": "bi-laptop",
        "description": "Gain useful digital, creative and technical skills for school, work and business.",
        "live": True,
        "subjects": [
            ("Basic Computer Skills", "basic-computer-skills", "Get comfortable with devices, files, office tools and internet safety.", True),
            ("Programming", "programming", "Learn programming fundamentals by writing and understanding real code.", True),
            ("Phone Flashing", "phone-flashing", "Understand mobile software maintenance and device-care fundamentals.", True),
            ("Photo Editing", "photo-editing", "Learn image-editing principles and create polished visual content.", True),
            ("Video Editing", "video-editing", "Plan, edit and export clear videos for learning and social platforms.", True),
            ("Account Boosting", "account-boosting", "Grow accounts ethically through audience insight and consistent content.", True),
            ("Content Creation", "content-creation", "Plan useful content and communicate clearly across digital channels.", True),
        ],
    },
    {
        "name": "Malawian Local Languages",
        "slug": "malawian-languages",
        "icon": "bi-translate",
        "description": "Explore Malawi's languages through self-paced vocabulary, pronunciation and cultural learning.",
        "live": False,
        "subjects": [
            ("Chichewa", "chichewa", "Build practical Chichewa vocabulary, pronunciation and everyday conversation.", False),
            ("Lhomwe", "lhomwe", "Learn useful Lhomwe phrases and foundational vocabulary.", False),
            ("Sena", "sena", "Practise Sena pronunciation and common everyday expressions.", False),
            ("Yao", "yao", "Explore Yao greetings, useful phrases and language foundations.", False),
            ("Tumbuka", "tumbuka", "Learn Tumbuka vocabulary and practise everyday conversation.", False),
            ("English", "english-local", "Practise useful English vocabulary and conversation for everyday life.", False),
        ],
    },
]

LESSON_SETS = {
    "Physics & Chemistry": [
        ("MSCE Physics: Motion and speed", "Physics", "Define speed, calculate distance and time, and interpret motion in everyday situations. <h2>Speed, distance and time</h2><p>Speed describes how far an object travels in a given time. Use <strong>speed = distance ÷ time</strong>. If a minibus travels 120 km in 2 hours, its average speed is 60 km/h.</p>", "speed"),
        ("Forces and Newton's laws", "Physics", "A force is a push or pull that can change an object's motion or shape. <h2>Balanced forces</h2><p>When forces are balanced, the resultant force is zero. An object remains at rest or continues at constant velocity.</p><div class='callout'><strong>Note:</strong> Weight is the force of gravity acting on a mass.</div>", "zero"),
        ("Introduction to acids and bases", "Chemistry", "Acids and bases have characteristic properties. Indicators such as litmus help distinguish them. <h2>Using the pH scale</h2><p>A pH below 7 is acidic, 7 is neutral, and above 7 is alkaline.</p>", "7"),
    ],
    "Programming": [
        ("Programming: your first Python program", "Python basics", "A program is a set of instructions a computer follows. Python is a readable, general-purpose programming language.<pre><code class='language-python'>name = \"Thoko\"\nprint(f\"Hello, {name}!\")</code></pre><h2>Run your first line</h2><p>The <code>print()</code> function displays text or values. Text is written inside quotation marks.</p><div class='callout'><strong>Note:</strong> Python uses indentation to group related instructions.</div>", "Thoko"),
        ("Variables and simple data types", "Python basics", "A variable is a name that refers to a value. Use clear names that explain what the value represents.<pre><code class='language-python'>learner = \"Memory\"\nage = 16\nprogress = 0.75\nis_enrolled = True</code></pre><p>Common types include strings, integers, floating-point numbers and booleans.</p>", "16"),
        ("Make decisions with if statements", "Python basics", "Conditional statements let a program choose an action based on a condition.<pre><code class='language-python'>score = 68\nif score >= 50:\n    print(\"Pass\")\nelse:\n    print(\"Keep practising\")</code></pre><p>Indentation shows which instructions belong to each branch.</p>", "Pass"),
    ],
    "Chichewa": [
        ("Chichewa greetings and introductions", "Everyday greetings", "Greetings are an important part of respectful conversation. <h2>Useful greetings</h2><ul><li><strong>Moni</strong> — Hello</li><li><strong>Muli bwanji?</strong> — How are you? (polite)</li><li><strong>Ndili bwino</strong> — I am fine</li><li><strong>Zikomo</strong> — Thank you</li></ul><div class='callout'><strong>Pronunciation note:</strong> Say each word clearly and listen for the vowels. In Chichewa, vowels are generally pronounced consistently.</div>", "Zikomo"),
        ("Introducing yourself in Chichewa", "Everyday greetings", "Use <strong>Dzina langa ndi...</strong> to say “My name is...”. For example: <em>Dzina langa ndi Thoko.</em><p>To ask someone's name, you can say: <strong>Dzina lanu ndani?</strong></p>", "Thoko"),
        ("Everyday numbers", "Useful vocabulary", "Practise numbers in context: <strong>imodzi</strong> (one), <strong>ziwiri</strong> (two), <strong>zitatu</strong> (three), <strong>zinayi</strong> (four), and <strong>zisanu</strong> (five).", "ziwiri"),
    ],
}

DEFAULT_LESSONS = [
    ("Getting started", "Introduction", "Begin with the key ideas in this topic. Read each explanation carefully, connect it to examples in everyday life, and try the practice questions.", "idea"),
    ("Core ideas and examples", "Key concepts", "Work through the central concepts in this lesson. Make short notes in your own words, then compare your understanding with the examples provided.", "examples"),
    ("Practice and review", "Practice", "Review the main ideas and check your understanding. Regular practice helps you remember concepts and use them confidently.", "practice"),
]


def build_curriculum():
    for track_data in CURRICULUM:
        track = Track.query.filter_by(slug=track_data["slug"]).first()
        if not track:
            track = Track(
                name=track_data["name"],
                slug=track_data["slug"],
                icon=track_data["icon"],
                description=track_data["description"],
                supports_live_tutoring=track_data["live"],
            )
            db.session.add(track)
            db.session.flush()
        if track.slug == "secondary-school" or track.slug == "secondary-education":
            track.monthly_price_self_paced = 4000
            track.monthly_price_live = 10000
        elif track.slug == "computer-skills":
            track.monthly_price_self_paced = 4000
            track.monthly_price_live = 10000
        elif track.slug == "malawian-languages" or track.slug == "malawian-local-languages":
            track.monthly_price_self_paced = 2500
            track.monthly_price_live = None
        track.currency = "MK"
        for subject_name, subject_slug, description, supports_live in track_data["subjects"]:
            image_id, icon_class = SUBJECT_VISUALS[subject_slug]
            subject = Subject.query.filter_by(slug=subject_slug).first()
            if not subject:
                subject = Subject(
                    track=track,
                    name=subject_name,
                    slug=subject_slug,
                    description=description,
                    supports_live_tutoring=supports_live,
                )
                db.session.add(subject)
                db.session.flush()
            subject.image_url = f"{IMAGE_ROOT}{image_id}{IMAGE_PARAMS}"
            subject.icon_class = icon_class
            if subject.modules:
                continue
            lesson_data = LESSON_SETS.get(subject_name, DEFAULT_LESSONS)
            module_names = list(dict.fromkeys(item[1] for item in lesson_data))
            for module_index, module_name in enumerate(module_names, start=1):
                module = Module(subject=subject, title=module_name, position=module_index)
                db.session.add(module)
                db.session.flush()
                topic = Topic(module=module, title=f"{module_index}.1 {module_name}", position=1)
                db.session.add(topic)
                db.session.flush()
                position = 1
                for title, lesson_module, content, answer in lesson_data:
                    if lesson_module != module_name:
                        continue
                    slug = f"{subject.slug}-{position}"
                    db.session.add(Lesson(
                        module=module,
                        topic=topic,
                        title=title,
                        slug=slug,
                        position=position,
                        order_index=position,
                        content=content if "<" in content else f"<p>{content}</p>",
                        quiz_question=f"Quick check: {title.split(':')[-1].strip()} — what is the key answer?",
                        quiz_options="",
                        quiz_answer=answer,
                    ))
                    position += 1


def build_admin():
    admin_email = os.environ.get("ADMIN_EMAIL", "").strip()
    admin_password = os.environ.get("ADMIN_PASSWORD", "").strip()
    if not admin_email or not admin_password:
        print("Admin account was not changed or created. Set ADMIN_EMAIL and ADMIN_PASSWORD, then rerun seed.py.")
        return
    if len(admin_password) < 12:
        raise RuntimeError("ADMIN_PASSWORD must be at least 12 characters.")

    admin = User.query.filter_by(email=admin_email.lower()).first()
    if not admin:
        admin = User(
            name="Anzeru Administrator",
            email=admin_email.lower(),
            role="admin",
            subscription_status="ACTIVE",
            trial_ends_at=datetime.now(timezone.utc) + timedelta(days=3650),
        )
        db.session.add(admin)
    admin.set_password(admin_password)


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        ensure_user_identity_columns()
        ensure_subject_visual_columns()
        ensure_track_pricing_columns()
        ensure_lesson_duration_column()
        ensure_netacad_lesson_columns()
        build_curriculum()
        ensure_netacad_topics()
        build_admin()
        db.session.commit()
        print("Anzeru Central database seeded.")
        if os.environ.get("ADMIN_EMAIL") and os.environ.get("ADMIN_PASSWORD"):
            print("Administrator credentials were updated from environment variables.")
