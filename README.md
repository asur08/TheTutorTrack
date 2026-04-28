# TutorTrack AI

A Flask web application for independent tutors to manage courses, students, attendance, fees, and AI-powered student insights.

---

## Features

| Area | Details |
|---|---|
| **Auth** | Email/OTP signup, login, forgot-password with timed tokens, admin approval queue |
| **Courses** | Create courses, invite students, track topics and attendance |
| **Fee Ledger** | Per-student fee settings, auto due generation, UPI payment tracking, teacher confirmation flow |
| **Student Portal** | Students view their own fee dues, claim payments |
| **Admin Dashboard** | User management, role assignment, teacher approval, account suspension/deletion, support tickets |
| **AI Insights** | Gemini-powered student performance analysis per course |
| **Class Analytics** | Per-class radar chart (avg exam score % across batches), tab-based detail view (Overview, Students, Schedule, Attendance) |
| **Attendance Engine** | Exception-based attendance (all-present default, teacher unchecks absences), per-session mark/edit |
| **Parent Dashboard** | Radar chart, pending homework, syllabus progress, attendance rate per enrolled child |
| **Upgrade Prompt** | Gold glassmorphism upgrade page at `/upgrade` (₹249/month Pro plan, Free vs Pro comparison) |
| **Settings** | Profile management, UPI ID, self-delete account |

---

## Tech Stack

- **Backend:** Python 3.9 · Flask 3 · Flask-Login · Flask-SQLAlchemy · Flask-Mail
- **Auth tokens:** `itsdangerous` URLSafeTimedSerializer (password reset)
- **AI:** Google Gemini API (`google-generativeai`)
- **Database:** SQLite (local) · PostgreSQL (production via `DATABASE_URL`)
- **Frontend:** Jinja2 templates · Tailwind CSS (CDN) · Material Design 3 icons
- **Deployment:** Gunicorn · Render

---

## Project Structure

```
app.py                  # Main Flask application — models, routes, business logic
ncert_data.py           # NCERT syllabus reference data for AI insights
gunicorn_config.py      # Gunicorn worker config for production
requirements.txt        # Python dependencies
.env.example            # Environment variable reference

templates/
  base.html                          # Dashboard shell (sidebar + topbar)
  base_auth.html                     # Auth page shell (centered card)
  base_student.html                  # Student portal shell
  index.html                         # Teacher dashboard (courses overview)
  course.html                        # Course detail (students, marks, topics)
  teacher_ledger.html                # Fee ledger for teachers
  student_portal.html                # Student home
  student_fees.html                  # Student fee dues view
  admin_dashboard.html               # Admin control panel
  settings.html                      # User settings
  login.html                         # Login
  signup.html                        # Sign up
  verify.html                        # OTP verification
  forgot_password.html               # Forgot password — request reset link
  reset_password.html                # Reset password — set new password via token
  teacher_dashboard.html             # Teacher dashboard (stitch design reference)
  class_detail.html                  # Class detail — 4-tab view (Overview/Students/Schedule/Attendance) with radar chart
  class_management_ledger.html       # Class management ledger (stitch design reference)
  teacher_fee_ledger_verification.html  # Teacher fee verification (stitch design reference)
  student_fee_payment_dashboard.html # Student fee payment dashboard (stitch design reference)
  parent_portal_paywall.html         # Parent portal (stitch design reference)
  secure_authentication.html         # Authentication (stitch design reference)
  upgrade_prompt.html                # Pro plan upgrade page (gold glassmorphism)

static/
  manifest.json         # PWA manifest
  sw.js                 # Service worker
  icons/                # App icons
```

---

## Local Setup

```bash
# 1. Clone
git clone https://github.com/asur08/tutortrack-ai.git
cd tutortrack-ai

# 2. Create virtual environment
python3 -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env — set FLASK_SECRET_KEY and GEMINI_API_KEY at minimum

# 5. Run
flask run
# or
python app.py
```

App will auto-create `instance/tutortrack.db` (SQLite) on first run and run schema migrations.

---

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `FLASK_SECRET_KEY` | Yes | Secret key for session signing and password reset tokens |
| `GEMINI_API_KEY` | Yes | Google Gemini API key for AI student insights |
| `DATABASE_URL` | No | PostgreSQL URL — falls back to SQLite if not set |
| `MAIL_SERVER` | No | SMTP server (default: `smtp.gmail.com`) |
| `MAIL_PORT` | No | SMTP port (default: `587`) |
| `MAIL_USE_TLS` | No | TLS flag (default: `true`) |
| `MAIL_USERNAME` | No | SMTP login email |
| `MAIL_PASSWORD` | No | SMTP app password |

---

## User Roles

| Role | Access |
|---|---|
| `admin` | Full access — user management, approvals, all dashboards |
| `teacher` | Course management, fee ledger, AI insights (requires admin approval) |
| `student` | Student portal and fee dues only |

The first registered user is automatically promoted to master admin.

---

## Password Reset Flow

1. User visits `/forgot-password` and submits their email.
2. If the account exists, a signed time-limited token (valid 1 hour) is emailed via Flask-Mail.
3. User clicks the link → `/reset-password/<token>`.
4. Token is verified; on success, user sets a new password (hashed with `pbkdf2:sha256`).
5. The form always shows the same flash message on submission to prevent email enumeration.

---

## Deployment (Render)

1. Push to GitHub — Render auto-deploys on push to `main`.
2. Set all required environment variables in the Render dashboard.
3. Set `DATABASE_URL` to your Render PostgreSQL instance URL.
4. Build command: `pip install -r requirements.txt`
5. Start command: `gunicorn app:app`

---

## Changelog

### 2026-04-28
- Added `class_detail.html` — 4-tab class analytics view (Overview with Chart.js radar, Students, Schedule, Attendance)
- Added `/class/<class_id>` route (teacher-only class detail page)
- Added `/api/analytics/radar/<class_id>` API route — returns avg exam score % per exam across all batches
- Added exception-based attendance engine: all students marked present by default, teacher unchecks absences
- Added parent dashboard with radar chart, pending homework, syllabus coverage, attendance rate per child
- Added `upgrade_prompt.html` — gold glassmorphism Pro plan page (₹249/month, Free vs Pro comparison table)
- Redesigned auth templates (login, signup, verify, forgot-password, reset-password) with dark luxury style
- Redesigned `base_auth.html` and `index.html` with dark cinematic glassmorphism

### 2026-04-27
- Added `Flask-WTF` CSRF protection — all POST forms across every template now include `csrf_token()`
- Added `Flask-Limiter` rate limiting: signup/forgot-password capped at 5/hour, login at 10/minute
- Fixed session fixation: `session.clear()` called before `login_user()` on successful authentication
- Fixed auto-migration running on every restart: wrapped one-time UPDATE statements in `MigrationLog` check
- Fixed OTP/email failure logs leaking plaintext OTPs in server output
- Fixed debug mode hardcoded to `True`: now reads `FLASK_DEBUG` environment variable
- Updated `requirements.txt`: added `Flask-WTF>=1.2.0` and `Flask-Limiter>=3.5.0`

### 2026-04-26
- Added `institute_name` field to User model (optional, for future enterprise grouping)
- Implemented secure forgot-password / reset-password flow using `itsdangerous` timed tokens
- Added "Forgot password?" link on login page
- Fixed login 500: catch `AttributeError` from legacy `scrypt` password hashes unsupported on Python 3.9 + LibreSSL; affected users are directed to reset their password
- Fixed deploy 500: added missing `itsdangerous` to `requirements.txt`
- Migrated all templates to Tailwind CSS + Material Design 3
- Added automated fee ledger with UPI tracking and teacher verification queue
- Added admin user management, role dropdown, settings page with self-delete
