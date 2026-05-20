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
- **Frontend:** Jinja2 templates · Tailwind CSS (CDN, custom config) · Lucide icons (pinned v1.16.0 + SRI) · Poppins + Open Sans typography
- **SEO:** Schema.org JSON-LD structured data · Open Graph / Twitter meta tags
- **Security:** Flask-Talisman CSP (nonce-based inline scripts) · Flask-WTF CSRF · Flask-Limiter rate limiting
- **Deployment:** Gunicorn · Render

---

## Project Structure

```
app/
  __init__.py             # Flask app factory, extensions, blueprint registration
  config.py               # Config classes (Dev/Prod/Test)
  context_processors.py   # Jinja2 context (teacher courses, g-cached)
  decorators.py           # @role_required, @teacher_required, @admin_required
  models.py               # SQLAlchemy models (User, CourseClass, StudentProfile, etc.)
  services/
    payment_service.py    # Razorpay integration, subscription logic

blueprints/
  auth.py                 # Login, signup, OTP, forgot-password, Google OAuth
  teacher_content.py      # Teacher dashboard, courses, AI insights
  uploads.py              # File upload handling (configurable UPLOAD_FOLDER)

app.py                    # Entry point — imports app factory
ncert_data.py             # NCERT syllabus reference data for AI insights
gunicorn_config.py        # Gunicorn worker config for production
requirements.txt          # Python dependencies
.env.example              # Environment variable reference

templates/
  base.html               # Dashboard shell (sidebar + topbar)
  base_public.html        # Public pages shell (header, footer, mobile nav drawer)
  base_auth.html          # Auth page shell (centered card)
  base_student.html       # Student portal shell
  landing.html            # Marketing landing page (hero, features, pricing, FAQ, CTA)
  index.html              # Teacher dashboard (courses overview)
  course.html             # Course detail (students, marks, topics)
  ...                     # (20+ additional templates for all portals)

static/
  manifest.json           # PWA manifest
  sw.js                   # Service worker
  icons/                  # App icons

graphify-out/             # Knowledge graph outputs (auto-generated)
  graph.json              # 774 nodes, 1,463 edges, 22 communities
  graph.html              # Interactive HTML visualization
  GRAPH_REPORT.md         # Architecture analysis report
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

### 2026-05-19 — Landing Page Revamp & Codebase Modularization
- **Codebase modularized**: Monolithic `app.py` split into `app/` package (factory pattern), `blueprints/` (auth, teacher_content, uploads), `app/services/`, `app/decorators.py`, `app/context_processors.py`
- **Landing page redesigned** with new design system: primary orange (#EA580C), Poppins + Open Sans typography, Lucide icons (v1.16.0 + SRI hash)
- **13 bug fixes** committed to `templates/landing.html` and `templates/base_public.html`:
  - Fixed pricing toggle (monthly/annual) broken JS reference
  - Added CSP nonce to all inline `<script>` tags (`nonce="{{ csp_nonce() }}"`)
  - Added Schema.org JSON-LD structured data (SoftwareApplication + FAQPage)
  - Added Open Graph and Twitter Card meta tags
  - Added `loading="lazy"` to all below-fold images, `fetchpriority="high"` to hero
  - Fixed mobile nav drawer toggle (was non-functional)
  - Added sticky header with scroll-based shadow
  - Replaced placeholder testimonial avatars with `ui-avatars.com` generated initials
  - Fixed FAQ accordion aria attributes (`aria-expanded`, `aria-controls`)
  - Indian number formatting for pricing (`toLocaleString('en-IN')`)
  - Added skip-to-content link for accessibility
  - Form double-submit protection on all CTAs
  - Footer year auto-updates via JS
- **Knowledge graph generated** via graphify: 774 nodes, 1,463 edges, 22 communities — interactive visualization at `graphify-out/graph.html`
- **God nodes identified** (highest connectivity): User (67 edges), CourseClass (46), Services pkg (38), teacher.py (38), StudentProfile (29)
- **Security fixes**: OTP verification now uses timing-safe comparison; AI credits only deducted on successful responses; Razorpay service no longer uses placeholder credentials; upload paths moved from `static/` to configurable `UPLOAD_FOLDER`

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
