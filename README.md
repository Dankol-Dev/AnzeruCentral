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
$env:SECRET_KEY = "replace-this-with-a-long-random-value"
$env:FLASK_DEBUG = "1"
python app.py
```

Open <http://127.0.0.1:5000>. The SQLite database is created at `instance/anzeru_central.db`; uploaded assets are stored under `static/uploads/`.

The seed command creates the starter curriculum and an administrator:

- Email: `admin@anzerucentral.mw`
- Password: `Admin123!`

Change the seeded administrator password before exposing the application beyond local development. Set `DATABASE_URL` to a SQLAlchemy-compatible PostgreSQL or MySQL URL to use another database.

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
