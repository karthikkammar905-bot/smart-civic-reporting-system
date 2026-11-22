# Smart Civic Reporting System

A web platform where citizens report civic problems (potholes, garbage, broken streetlights, water and drainage issues) with a photo and GPS location, and municipal staff assign, track and resolve them. **AI reads each complaint** to pick the category and priority, spot duplicate reports, and flag suspicious ones.

Team mini project, Government Engineering College, Haveri (CSE).
Stack: HTML/CSS/JavaScript, Python Flask, SQLite, Leaflet + OpenStreetMap, Chart.js.

## Quick start (Windows / Linux / macOS)

```bash
# 1. Python 3.9 or newer is required
python -m venv venv
venv\Scripts\activate            # Windows      (Linux/macOS: source venv/bin/activate)
pip install -r requirements.txt

# 2. Optional: load demo users and 20 sample complaints
python seed_demo.py

# 3. Run
python app.py
```
Open http://127.0.0.1:5000

The database (`instance/civic_reports.db`) is created automatically on first run. Internet is needed in the browser for the map tiles (OpenStreetMap), Leaflet and Chart.js.

## Logins

| Role | Email | Password |
|---|---|---|
| Administrator | admin@civic.local | admin123 (**change it**: set `ADMIN_PASSWORD` before first run) |
| Officer (after `seed_demo.py`) | roads@demo.local, waste@demo.local, water@demo.local, power@demo.local, drain@demo.local | demo123 |
| Citizen (after `seed_demo.py`) | citizen1@demo.local ... citizen4@demo.local | demo123 |

## What you get

**Citizen:** register/login, forgot password (6-digit email code, expires in 10 minutes), report with photo + GPS + map pin, voice dictation, live AI suggestions while typing, duplicate warning ("someone already reported this, add your support"), track by ID (CMP-101), status timeline, notifications, feedback rating after resolution, English/Kannada interface, dark mode.

**Officer:** sees only their department, updates status/priority/category, adds remarks.

**Admin:** all complaints with filters + search, assign departments, merge duplicates, manage users, analytics (Chart.js), department statistics, hotspots, CSV export, AI Lab (accuracy, playground, retrain).

**Public:** complaint map with hotspots, tracking without login, SMS reporting simulator.

## AI features (pure Python, no ML library needed)

| Feature | Method |
|---|---|
| Category (7 classes) | Naive Bayes on cleaned words, with Kannada support |
| Priority | Keyword safety rules + Naive Bayes, raised when many citizens are affected |
| Duplicate detection | TF-IDF cosine similarity + GPS distance (or place-name overlap) |
| Spam / suspicious flags | Rule-based scoring; flagged for review, never auto-blocked |
| Learning | Staff-reviewed categories are added to training when "Retrain" is pressed (and at start-up) |

Details: `docs/AI_ENGINE.md`.

## Tests

```bash
python -m unittest discover -s tests -v
```
36 tests cover the AI, the citizen/officer/admin flows, CSRF, uploads, SMS and Kannada. They use a temporary database.

## Settings (environment variables, all optional)

| Variable | Purpose |
|---|---|
| `ADMIN_PASSWORD` | Password of the default admin (before first run) |
| `SECRET_KEY` | Session signing key (otherwise generated once and stored in `instance/secret_key`) |
| `CIVIC_DB` | Path of the database file |
| `SMS_SIMULATOR` | `0` hides the SMS simulator page |
| `SMS_WEBHOOK_TOKEN` | If set, the SMS gateway webhook must send this token |
| `FLASK_DEBUG` | `1` for development auto-reload |
| `DATABASE_URL` | Supabase PostgreSQL connection string. Leave empty to use the local SQLite file |
| `SUPABASE_URL`, `SUPABASE_KEY`, `SUPABASE_BUCKET` | Photo storage in Supabase (only needed on Render). Bucket defaults to `complaint-photos` |
| `HOST` | `0.0.0.0` lets other devices on your Wi-Fi open the site |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Send real password-reset emails (e.g. Gmail with an App Password). If `SMTP_HOST` is not set, reset codes are printed in the terminal (demo mode) |

## Project structure

```
app.py            routes (citizen, officer, admin, API)
config.py         categories, departments, thresholds
database.py       SQLite schema and initialisation
services.py       complaint creation, routing, notifications, SMS, analytics
i18n.py           English -> Kannada translations
ai/               nlp.py, engine.py, training_data.py, evaluate.py
templates/        Jinja2 pages        static/  css, js, uploads
tests/            automated tests     docs/    module documentation
seed_demo.py      demo data
```

## Documentation

`docs/MODULES.md` modules and features · `docs/DATABASE.md` tables · `docs/AI_ENGINE.md` the AI · `docs/PHASES.md` mapping to your 6 development phases · `docs/TESTING.md` · `docs/VIVA_QA.md` demo script and likely questions.

## Honest limitations

* SMS is **simulated** (messages are logged and shown in the simulator). A real gateway such as Twilio can post to `/api/sms/incoming`.
* The AI is small. Category accuracy was 92% on 40 test sentences we wrote ourselves; real data will differ, and Kannada coverage is limited. It improves as officers confirm categories.
* The Kannada translations should be reviewed by a native speaker.
* Voice dictation works in Chrome/Edge only.
* For real deployment use a production server (e.g. `gunicorn`/`waitress`), HTTPS, and a strong admin password. SQLite suits a college project and small cities; use PostgreSQL for large scale.
