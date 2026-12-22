# Anzeru Central

A responsive Flask learning platform for Malawian secondary-school subjects, practical computer skills, and local languages.

## Requirements

- Python 3.11 or newer
- Internet access to load Bootstrap, Bootstrap Icons, and Prism.js from their CDNs
- Hero and track photos load from Unsplash; CSS gradients and patterns provide offline fallbacks

## Run locally (Windows PowerShell)

From the project directory:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python seed.py
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
$env:FLASK_DEBUG = "1"
python app.py
```

Open <http://127.0.0.1:5000>. The SQLite database is created at `instance/anzeru_central.db`; uploaded assets are stored under `static/uploads/`.

The seed command creates the starter curriculum. It does not create or change an administrator account unless credentials are supplied securely:

```powershell
$env:ADMIN_EMAIL = "your-admin@example.com"
$env:ADMIN_PASSWORD = "use-a-long-unique-password"
python seed.py
```

Set `SECRET_KEY` to a long random value outside local debug mode. Use `DATABASE_URL` to select PostgreSQL/MySQL in production.

## Deploy on Vercel

In **Project Settings → Environment Variables**, set `SECRET_KEY` to a long random value for every environment you deploy (Production, Preview, and Development as needed), then redeploy. Generate a value with `python -c "import secrets; print(secrets.token_hex(32))"`; do not commit it to the repository. Vercel imports the WSGI application as `app:app`, so the `SECRET_KEY` must be available when that module is loaded. The app now fails with a direct configuration message if Vercel starts without it.

Set `DATABASE_URL` to a persistent hosted database for production. Vercel's local filesystem is ephemeral, so the default SQLite database and locally stored uploads are not durable across deployments or function instances.

## Deploy on Render

Use `pip install -r requirements.txt` as the build command and `gunicorn app:app --bind 0.0.0.0:$PORT` as the start command. Set `SECRET_KEY` in the Render service's environment variables to a long random value. Set `DATABASE_URL` to a persistent database for production; instance-local SQLite and uploads are not durable across deploys. The `python app.py` fallback also binds to `0.0.0.0` and uses Render's `PORT` when available.

## Tests

```powershell
python -m unittest discover -s tests -v
```

## Notes

- Subscription plans are listed at `/subscribe`: Anzeru Pro is MK 4,000/month, Pro + Live Tutoring is MK 10,000/month, and 3-month prices are marked coming soon. Airtel Money, TNM Mpamba, MTN/M-Pesa, and Mukuru are checkout placeholders; payments are not processed.
- Students can register and log in with email or a supported Malawi, Zambia, South Africa, or Mozambique mobile number; profile settings manage contact details, interests, password, and avatar.
- Run `python seed.py` after upgrading to migrate existing SQLite user tables for optional email and regional phone fields.
- Footer social links and the call number can be configured with `CONTACT_WHATSAPP_URL`, `CONTACT_FACEBOOK_URL`, `CONTACT_TELEGRAM_URL`, and `CONTACT_CALL_NUMBER`; unset values display as placeholders. The footer email defaults to `anzerucentralmw@gmail.com` and can be overridden with `CONTACT_EMAIL`.
- Only Secondary School and Computer Skills tracks support live tutoring. Malawian Local Languages are self-paced only.
- Subject cards show total estimated lesson time; lesson estimates default to 15 minutes and can be edited in Admin → Lessons.
- Lesson HTML is trusted administrator-authored content. Restrict admin credentials and review any HTML before publishing.
