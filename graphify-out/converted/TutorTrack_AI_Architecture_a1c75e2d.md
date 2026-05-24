<!-- converted from TutorTrack_AI_Architecture.docx -->


TutorTrack AI
Comprehensive Technical Architecture Document

Reverse-Engineered Architecture | System Design | Feature Breakdown


# Table of Contents
1. Executive Summary	3
2. System Overview & Technology Stack	4
3. Diagram 1 — System Architecture Overview	5
4. Codebase Structure & File Organisation	6
5. Database Architecture & ERD	8
Diagram 2 — Entity-Relationship Diagram (ERD)	9
6. Authentication Architecture	11
Diagram 3 — Authentication Flow	12
7. API Architecture	13
Diagram 4 — API Endpoint Map	15
8. Frontend Architecture	17
Diagram 5 — Template / Component Tree	18
9. Feature-by-Feature Technical Breakdown	19
9.1  Vision-Powered Grading (OCR)	19
9.2  Generative Quiz Engine	20
9.3  Smart Parental Engagement	21
9.4  Interactive Quest Maps	21
9.5  Dynamic Class Analytics	22
9.6  Smart Attendance Engine	22
9.7  Automated Fee Ledger	23
9.8  Multi-Role Ecosystem	24
9.9  NCERT Syllabus Integration & Batch Workspace	24
9.10 Security & UX Excellence	25
10. AI Integration Deep Dive	26
Diagram 6 — AI Integration Flow	27
11. Data Flow Example — Vision Grading End-to-End	28
Diagram 7 — Vision Grading Data Flow	28
12. Feature Dependency Map	29
Diagram 8 — Feature Dependency Map	29
13. Deployment Architecture	30
14. Technology Decision Rationale	31
15. Code Patterns & Best Practices	33
16. Appendix A — API Endpoint Reference	34
17. Appendix B — Database Schema Reference	38
18. Appendix C — Dependencies List	41

# 1. Executive Summary
TutorTrack AI is a full-stack web application built for independent tutors and small tutoring institutes. It automates the paperwork that gets in the way of teaching — attendance, fee collection, grading, parent communication — and layers Google Gemini AI on top to generate insights, quiz questions, and personalised parent reports that would otherwise take hours to write.
Think of it like this: if a tutor's day is a restaurant kitchen, TutorTrack AI is both the ordering system AND a sous-chef who can cook certain dishes automatically.

### Key Architectural Principles
- Monolith-first: Everything lives in one app.py file — fast to build, easy to deploy, one file to rule them all.
- Server-rendered HTML: Jinja2 templates + Tailwind CSS. No separate React app in production (the FastAPI/Next.js archive is a discarded experiment).
- AI as an enhancement layer: Every AI call has a fallback — if Gemini is down, a sensible default message is shown instead of an error.
- Role-based trust model: admin > teacher > student > parent. Every route checks the logged-in user's role before doing anything.
- Dual-database strategy: SQLite for local development (zero config), PostgreSQL in production via Supabase (full power).

# 2. System Overview & Technology Stack
TutorTrack AI follows a classic three-tier architecture: a web browser at the front, a Python/Flask server in the middle, and a database at the back. Google Gemini AI floats above everything as an external intelligence service that the server calls when needed.
### Technology Stack — Every Tool and Why It's There

# 3. Diagram 1 — System Architecture Overview
The diagram below shows every layer of TutorTrack AI and how they connect. Read it top-to-bottom: a user's browser is at the top, the database is at the bottom.



# 4. Codebase Structure & File Organisation
The entire application is intentionally minimal in file count. One large file (app.py) contains models, routes, and business logic. Templates are pure HTML with Jinja2 placeholders.
### File Tree — What Every File Does

### Module Map Inside app.py — What Talks to What
Think of app.py as a city. Here are the neighbourhoods:

# 5. Database Architecture & Schema
TutorTrack AI uses a relational database. Think of it as a giant spreadsheet where each table is one sheet, and columns in different sheets link to each other via ID numbers (called foreign keys). Below is every table, every column, and what it means.
### All Database Tables — Quick Reference


# Diagram 2 — Entity-Relationship Diagram (ERD)
Each box below is a database table. The arrows show which tables are connected. FK = Foreign Key (a column that points to another table's ID).

### Key Design Decisions — Why the Schema Looks This Way

# 6. Authentication Architecture
TutorTrack AI has two authentication methods: OTP email signup and Google OAuth (Sign in with Google). Once logged in, sessions are kept alive using Flask-Login's session cookie mechanism — no JWT tokens are used in the main app (the fastapi-archive has JWT code, but it's not in production).
### The Three Authentication Paths
PATH A: New Teacher Signs Up via Email

PATH B: Login with Email + Password

PATH C: Google OAuth (Sign in with Google)

### Password Reset Flow (Forgot Password)
PATH D: Forgot Password


# Diagram 3 — Authentication Flow


# 7. API Architecture
TutorTrack AI uses a hybrid approach: most pages are server-rendered HTML (you get a full page back). A minority of endpoints return JSON (for AJAX calls and mobile). All endpoints are defined in app.py.
### How Every Request is Authenticated
- Server-rendered pages: @login_required decorator. If not logged in, Flask redirects to /login.
- JSON API endpoints: Same @login_required. Returns 401 JSON if not authenticated.
- Role check: Most routes do: if current_user.role != 'teacher': return 'Unauthorized', 403
- CSRF protection: All POST forms include a hidden csrf_token() field, verified by Flask-WTF.

### Error Handling Pattern
Flask uses standardised error patterns throughout:
- User-facing routes: flash('Error message', 'error') + redirect()
- JSON API routes: return jsonify({'error': 'message'}), 400 or 403 or 500
- Access denied: abort(403) — renders the custom 403.html template
- Not found: get_or_404() — auto-aborts with 404 if DB record missing

### Complete API Endpoint Reference (see Appendix A for full table)
Below are the major route groups:

# Diagram 4 — API Endpoint Map

# 8. Frontend Architecture
TutorTrack AI's frontend is server-rendered using Flask's Jinja2 templating engine. There is no separate React/Next.js app in production (the fastapi-archive folder contains an abandoned experiment). Pages are styled with Tailwind CSS loaded from a CDN — no build step required.
### How Jinja2 Works (Simple Explanation)
Think of Jinja2 templates like a Microsoft Word mail-merge document. The template is the letter with blanks ({{ student.name }}), and Flask fills in those blanks before sending the page to the browser.
### Template Inheritance (The Shell System)
Instead of copying the same sidebar/header into every page, all pages inherit from a 'base' template:

### State Management — How Data Gets to Pages
Jinja2 templates have no 'state management' in the React sense. Here's how data flows:
- Flask route fetches data from DB using SQLAlchemy queries.
- Route calls render_template('page.html', courses=courses, user=user, ...) passing variables.
- Template uses {{ courses }} and {% for course in courses %} loops to render the data.
- Dynamic updates (e.g. marking attendance) use JavaScript fetch() to call JSON API endpoints.

### JavaScript in Templates — The AJAX Pattern
For features that don't need a full page reload (like AI insight generation), templates use fetch():
fetch('/api/ai/student-insight/' + studentId)
.then(r => r.json())
.then(data => document.getElementById('insight').innerHTML = data.insight)

### Dark Glassmorphism Design Implementation

# Diagram 5 — Template / Component Tree

# 9. Feature-by-Feature Technical Breakdown
Each of the 12 core features is explained below: what triggers it, what code runs, what database tables are involved, and what the user sees.
## 9.1 Vision-Powered Grading (OCR)


## 9.2 Generative Quiz Engine


## 9.3 Smart Parental Engagement


## 9.4 Interactive Quest Maps


## 9.5 Dynamic Class Analytics


## 9.6 Smart Attendance Engine


## 9.7 Automated Fee Ledger


## 9.8 Multi-Role Ecosystem


## 9.9 NCERT Syllabus Integration & Batch Workspace

- ncert_data.py contains two dictionaries: NCERT_MATH_SYLLABUS and NCERT_SCIENCE_SYLLABUS, keyed by grade level.
- When a batch is created for a known grade+subject, the add_batch route loops through ncert_data.py and creates Topic records for each chapter.
- Teachers can add custom topics too (is_custom=True flag on the Topic model).
- The Batch Workspace shows a checklist of these topics. Teachers tick them as they complete each chapter.
- MasterSyllabus and CurriculumMaster tables also exist for database-stored syllabus references, providing a DB-backed fallback.

## 9.10 Security & UX Excellence

## 9.11 Value-Driven Monetization Strategy & Subscription Engine
TutorTrack AI has successfully transitioned from a flat-rate pricing system to a high-fidelity Per-Student-Per-Month (PSPM) monetization model. This model directly aligns the platform's revenue with the scale of the independent tutoring centers using our services, ensuring a value-driven cost structure.
The core of this strategy is the Pro Plan, priced at ₹75 per student/month (PSPM), which grants teachers, students, and parents full access to the AI-powered portal suite, automated ledger tracking, class analytics, and progress reports.
From a strategic and marketing standpoint, TutorTrack AI is positioned not merely as an administrative utility but as a "Premium Educational Asset." By establishing future pricing anchors at ₹149+, the platform is positioned as the "Gold Standard" for independent tutors. Two major value propositions drive this pitch:
1. The ROI of Time: By saving teachers approximately 8 hours per week in automated grading and monthly reporting (via the Vision OCR engine), the system saves teachers more than ₹10,000 in equivalent billable teaching hours. This makes the ₹75/student platform charge negligible compared to the massive administrative time savings.
2. The Professionalism Dividend: Tutors providing parents with a premium, real-time parent portal, automated attendance notifications, and automated billing receipts command a 20-30% premium on tuition fees.
From a technical architecture standpoint, the subscription engine relies on two main components:
- Student Count Engine: A server-side background cron job calculates platform usage by tallying the count of active unique student profiles linked to a teacher's batches in a given month.
- 90-Day Unlimited Trial: New teachers receive a 90-day trial with all premium features fully unlocked, allowing them to establish their rosters and invite parents prior to billing activation.

## 9.12 Hardened Portal Infrastructure (Phase 4)
In Phase 4, the platform underwent a comprehensive portal hardening cycle, establishing fallback mechanics, dynamic welcome widgets, and command utilities for the admin, teacher, student, and parent dashboards.
### Premium Empty States
Rather than blank panels, new users are greeted by high-fidelity 3D empty-state illustrations paired with context-specific onboarding Call-to-Actions (CTAs) that guide class creation, student enrollment, and batch setup.
### Teacher Quick-Actions
The Teacher Dashboard features a central command console for one-click access to critical daily actions: creating batches, scheduling classes, linking students, and managing the fee ledger.
### Parent-Child Linking Wizard
Parents benefit from a clean, 3-step onboarding wizard. By using a secure Family Access Code generated by the teacher, parents can link their portal accounts to their child's student record with zero manual verification friction.

# 10. AI Integration Deep Dive
TutorTrack AI makes 4 distinct types of Gemini API calls. Each call is isolated — if one fails, the others still work, and the feature has a sensible fallback message.

### Token Cost Implications
- Vision Grading: ~500-1500 tokens per image (image tokens count as text tokens in Gemini). Most expensive call.
- Quiz Generation: ~200-400 tokens per request. Moderate cost.
- Student Insight: ~100-200 tokens. Cheap.
- Parent Reports: ~100-200 tokens per student. Monthly bulk send of 30 students = ~6000 tokens. Very affordable.
- Cost Control: ai_credits field on User model tracks usage. get_ai_service_config() can route high-credit users to faster/cheaper models.

### The get_ai_service_config() Pattern
This helper function determines which Gemini model to use based on the user's subscription tier. It returns a (model_name, temperature) tuple:
def get_ai_service_config(user):
if user.subscription_tier == 'pro':
return 'gemini-2.5-pro', 0.3   # More powerful, slightly slower
return 'gemini-2.5-flash', 0.4  # Default: fast and cheap


# Diagram 6 — AI Integration Flow

# 11. Data Flow Example — Vision Grading End-to-End
This traces every step of data movement when a teacher photographs an answer sheet and TutorTrack AI grades it — from button click to score appearing in the database.

# Diagram 7 — Vision Grading Data Flow

# 12. Feature Dependency Map
This diagram shows which features depend on other features being set up first. If you want to build feature X, everything pointing TO X must exist first.

# Diagram 8 — Feature Dependency Map

# 13. Deployment Architecture
TutorTrack AI is deployed on Render.com — a cloud hosting platform similar to Heroku. The whole app runs as a single web service with GitHub auto-deploy.

### Environment Variables Required in Production

# 14. Technology Decision Rationale
For every major technology choice, here is the real reasoning behind it — including trade-offs accepted.
### Decision 1: Flask vs FastAPI

### Decision 2: Supabase vs Firebase

### Decision 3: Monolith vs Microservices

### Decision 4: Jinja2 Server-Side Rendering vs React/Next.js

### Decision 5: Session Auth vs JWT Tokens

### Decision 6: Exception-Based Attendance

# 15. Code Patterns & Best Practices
### Naming Conventions

### Common Code Idioms
1. Ownership check pattern (appears 30+ times):
batch = Batch.query.get_or_404(batch_id)
if batch.course_class.user_id != current_user.id: abort(403)

2. AI call with fallback pattern:
ai_result = 'Default fallback message'  # always define fallback first
if gemini_client:
try:
response = gemini_client.models.generate_content(...)
ai_result = response.text.strip()
except Exception as e:
print(f'Gemini error: {e}')  # log, don't crash

3. Migration guard pattern (prevents re-running on every deploy):
key = 'add_upi_id_column'
if not MigrationLog.query.filter_by(migration_key=key).first():
db.session.execute('ALTER TABLE users ADD COLUMN upi_id ...')
db.session.add(MigrationLog(migration_key=key))
db.session.commit()

4. Role guard pattern:
if current_user.role != 'teacher':
return 'Unauthorized', 403  # or: abort(403)


# 16. Testing & Verification Architecture
To guarantee long-term stability and guard against regression across all four roles, TutorTrack features a dedicated automated testing pipeline.
### Backdoor Testing Routes
Secure testing routes gated by the APP_ENV=testing configuration environment variable allow automated agents to bypass regular OAuth authentication. This allows fast, deterministic state initialization for daily E2E tests without exposing security vectors in production.
### Playwright Testing Bots
A suite of automated Playwright test bots continuously simulates authentic student, parent, teacher, and superadmin behaviors. These bots verify key path accessibility, dashboard metrics, and interactive flows before new updates are promoted to production.

# Appendix A — Complete API Endpoint Reference

# Appendix B — Full Database Schema Reference
### users table

### course_classes table

### fee_ledger table — Payment State Machine

### attendance table — Core Attendance Record

### quizzes table — AI-Generated Quiz Storage
### subscriptions table
Tracks active plan subscriptions, trial limits, and current billing periods per teacher (user_id).

# Appendix C — Python Dependencies (requirements.txt)

### Key Pattern: How Auth Works Between Files


Admin Dashboard — Architectural Updates (May 2026)
The following improvements were made to the Super Admin Dashboard as part of the May 2026 platform hardening and UX refinement sprint.
1. Tab Navigation Fix
Root Cause: The Framer Motion animate().finished.then() async promise chain in the showTab() function caused tabs to go blank when a user clicked another tab before the animation promise resolved.
Fix: Replaced the async pattern with a synchronous class toggle. The .hidden class is now added/removed immediately on click, guaranteeing content is always visible.
2. User Deletion — Soft Delete
Root Cause: The original delete_user route called db.session.delete(user), which raises an IntegrityError because related tables (Student Enrollment, FeeLedger, etc.) hold foreign keys to the User row without ON DELETE CASCADE.
Fix: delete_user now performs a safe soft-delete. The user row is retained but anonymised: account_status is set to deleted, fields are cleared, and is_suspended is set to True.
3. Live Badge Counts on Admin Tabs
The Approvals and Support Inbox tab buttons now render real-time numeric badges showing pending_teachers|length and open_tickets|length respectively.
4. E2E Test Coverage
A new Playwright spec (tests/admin-dashboard.spec.ts) was added covering navigation, badge counts, and deletion workflows. Tests use a testing-only backdoor login route.
Document updated: 2026-05-09 11:28 IST
| Version | 1.0 — May 2026 |
| --- | --- |
| Stack | Flask 3 · Jinja2 · SQLAlchemy · Gemini AI · Supabase |
| Deployment | Render · Gunicorn · PostgreSQL (prod) / SQLite (dev) |
| Audience | Builder / Product Owner — Technical deep-dive |
| Document Length | 30–50 pages | 8+ embedded diagrams |
| Who should read this document?
The builder (you) — the non-AI-specialist engineer who created this product and wants to understand every wire, bolt, and decision deeply enough to (a) explain it to anyone, (b) add new features confidently, and (c) avoid repeating avoidable mistakes in future projects. |
| --- |
| Layer | Technology | Why This Choice | Trade-off Accepted |
| --- | --- | --- | --- |
| Web Framework | Flask 3 (Python) | Simple to learn, huge ecosystem, perfect for monolith MVPs | Async support weaker than FastAPI |
| Database ORM | Flask-SQLAlchemy 3.1 | One model definition works for both SQLite and PostgreSQL | Raw SQL performance ceiling |
| Database (Dev) | SQLite | Zero setup — just a file on disk, instant first run | Not for production concurrency |
| Database (Prod) | PostgreSQL via Supabase | Managed, auto-backups, file storage bucket included | Monthly cost at scale |
| AI Engine | Google Gemini 2.5 Flash/Pro | Multimodal (vision + text), generous free tier, low latency | External dependency / API cost |
| Auth Library | Flask-Login | Session-cookie auth out of the box, plays well with SQLAlchemy | No JWT — stateful sessions |
| Password Reset | itsdangerous | Cryptographically-signed, time-limited tokens — no DB table needed | Token stored in URL (email link) |
| CSRF Protection | Flask-WTF | One-line integration, auto-validates all POST forms | Adds a hidden token to every form |
| Rate Limiting | Flask-Limiter | Stop brute-force on login/signup with 2 lines of code | Memory-based (not Redis) in dev |
| Email | Flask-Mail (SMTP) | Direct Gmail/SMTP sending, no third-party account required | Depends on SMTP credentials |
| OAuth | Authlib (Google) | Google Sign-In with minimal code — users skip OTP | Must register Google OAuth app |
| Migrations | Flask-Migrate (Alembic) | Version-controlled schema changes, rollback support | Must run flask db upgrade on deploy |
| Frontend CSS | Tailwind CSS (CDN) | Utility-first, no build step — link a CDN script in base.html | No tree-shaking in CDN mode |
| Icons | Material Design 3 | Consistent, professional icon set from Google | Slightly larger CDN payload |
| Deployment | Gunicorn + Render | One push-to-GitHub deploys automatically | Cold start delay on free tier |
| SYSTEM ARCHITECTURE DIAGRAM — TutorTrack AI |
| --- |
|  |
| ╔══════════════════════════════════════════════════════╗ |
| ║          USER'S BROWSER (Any Device)                ║ |
| ║  Chrome / Safari / Mobile App (PWA)                 ║ |
| ║  Sends HTTP requests, shows HTML pages              ║ |
| ╚══════════════════════╦═════════════════════════════╝ |
| ║  HTTP/HTTPS |
| ╔══════════════════════╩═════════════════════════════╗ |
| ║              RENDER.COM (Cloud Host)                ║ |
| ║  Gunicorn (4 workers) → Flask App (app.py)         ║ |
| ║  ┌─────────────────────────────────────────────┐   ║ |
| ║  │ ROUTE HANDLERS (500+ lines of routes)       │   ║ |
| ║  │  /login  /dashboard  /course/<id>           │   ║ |
| ║  │  /api/ai/vision-grade  /api/quiz/generate   │   ║ |
| ║  │  /teacher/ledger  /parent/dashboard  etc.   │   ║ |
| ║  └──────────────────┬──────────────────────────┘   ║ |
| ║                     │ calls                          ║ |
| ║  ┌──────────────────┼──────────────────────────┐   ║ |
| ║  │ BUSINESS LOGIC   │  SERVICES                │   ║ |
| ║  │  Auth / Roles    │  Email (Flask-Mail)       │   ║ |
| ║  │  Fee Calculator  │  QR Code Generator        │   ║ |
| ║  │  NCERT Seeder    │  OTP Generator            │   ║ |
| ║  └──────────────────┴──────────────────────────┘   ║ |
| ╚══════════╦═══════════════════════╦════════════════╝ |
| ║ SQLAlchemy ORM         ║ google.genai SDK |
| ╔══════════╩═══════╗   ╔═══════════╩═══════════════╗ |
| ║  DATABASE LAYER  ║   ║  GOOGLE GEMINI AI API     ║ |
| ║  Dev: SQLite     ║   ║  gemini-2.5-flash (text)  ║ |
| ║  Prod: PostgreSQL║   ║  gemini-2.5-flash (vision)║ |
| ║  (via Supabase)  ║   ║  Input: text / image      ║ |
| ║  20+ tables      ║   ║  Output: JSON / narrative  ║ |
| ╚══════════════════╝   ╚══════════════════════════╝ |
| ╔════════════════════════════════════════════════════╗ |
| ║  SUPABASE (Storage)                               ║ |
| ║  Bucket: homework-materials (private)             ║ |
| ║  Auth backup / Password recovery emails           ║ |
| ╚════════════════════════════════════════════════════╝ |
|  |
| Plain English: How does a page load?
1. You click a button. 2. Your browser sends a request to Render.com. 3. Gunicorn hands it to Flask. 4. Flask checks if you're logged in (Flask-Login). 5. Flask fetches data from the database (SQLAlchemy). 6. If AI is needed, Flask calls Google Gemini. 7. Flask fills in the HTML template (Jinja2). 8. Flask sends the finished HTML page back to your browser. |
| --- |
| TUTORTRACK AI — FILE STRUCTURE |
| --- |
| tutortrack-ai/ |
| ├── app.py                ← THE HEART. 3000+ lines. Models + Routes + Logic. |
| ├── ncert_data.py         ← Static dictionary: NCERT syllabus chapters by grade. |
| ├── gunicorn_config.py    ← 4 workers, 120s timeout for production. |
| ├── requirements.txt      ← Python package versions locked for reproducibility. |
| ├── .env.example          ← Template for secrets (never commit actual .env). |
| │ |
| ├── templates/            ← HTML pages (Jinja2 — Flask fills in the blanks) |
| │   ├── base.html         ← Dashboard shell: sidebar + topbar (teacher view) |
| │   ├── base_auth.html    ← Centered card shell for login/signup pages |
| │   ├── base_student.html ← Simplified shell for student portal |
| │   ├── index.html        ← Teacher's main dashboard (course cards) |
| │   ├── course.html       ← Course detail: students, marks, topics, batches |
| │   ├── class_detail.html ← 4-tab analytics: Overview/Students/Schedule/Attendance |
| │   ├── teacher_ledger.html ← Fee management page |
| │   ├── student_portal.html ← Student home page |
| │   ├── student_fees.html ← Student fee dues view |
| │   ├── admin_dashboard.html ← Admin control panel |
| │   ├── parent_dashboard.html ← Parent view of child's progress |
| │   ├── login.html / signup.html / verify.html ← Auth pages |
| │   ├── forgot_password.html / reset_password.html ← Password reset |
| │   ├── settings.html     ← User profile, UPI ID, delete account |
| │   └── upgrade_prompt.html ← Pro plan upsell (gold glassmorphism) |
| │ |
| ├── static/ |
| │   ├── manifest.json     ← PWA metadata (app name, colors, icons) |
| │   ├── sw.js             ← Service Worker (offline cache strategy) |
| │   └── icons/            ← 192px and 512px app icons |
| │ |
| └── fastapi-archive/      ← DISCARDED. Old FastAPI + Next.js experiment. |
| ├── backend/          ← FastAPI routes (not running in production) |
| └── frontend/         ← Next.js app (not running in production) |
| Section in app.py | Line Range (approx) | What It Does |
| --- | --- | --- |
| Imports & Config | 1–50 | Loads all libraries, reads .env file, creates Flask app object |
| Extension Setup | 50–100 | Initialises SQLAlchemy, Migrate, Mail, CSRF, Limiter, OAuth |
| Database Models | 100–350 | Defines all 20+ database tables as Python classes |
| Helper Functions | 350–450 | send_reset_email(), generate_upi_link(), get_ai_service_config() |
| Auth Routes | 450–650 | signup, verify OTP, login, logout, forgot-password, Google OAuth |
| Teacher Routes | 650–1100 | dashboard, course CRUD, batch management, topic management |
| Attendance Routes | 1100–1300 | create session, take attendance, save attendance |
| Vision Grading Routes | 1300–1400 | OCR upload endpoint, Gemini vision API call |
| Quiz Routes | 1400–1550 | generate quiz (Gemini), view quiz, submit quiz, score saving |
| Fee Ledger Routes | 1550–1750 | teacher ledger, generate dues, confirm payment, UPI QR |
| AI Insights Routes | 1750–1850 | per-student insight endpoint (Gemini text) |
| Parent Routes | 1850–1950 | parent dashboard, unlock deep insight |
| Admin Routes | 1950–2100 | user management, role changes, teacher approval, suspension |
| Student Portal Routes | 2100–2250 | student home, quest map API, homework, fee payment |
| Monthly Reports Route | 2250–2350 | Gemini-drafted bulk parent email dispatch |
| Settings Route | 2350–2450 | profile update, UPI ID, account self-delete |
| Error Handlers | 2450–2500 | 404, 403, 500 custom pages |
| Table Name | Purpose (Plain English) | Key Columns |
| --- | --- | --- |
| users | Every person who has an account — tutors, students, admins, parents | id, username(email), role, is_approved, upi_id, ai_credits |
| course_classes | A course a tutor teaches (e.g. 'Grade 10 Maths') | id, grade_level, subject, class_code, user_id(FK→users), monthly_fee |
| enrollments | Which student is enrolled in which course | id, student_id(FK→users), class_id(FK→course_classes), status |
| batches | A specific batch/group within a course (e.g. 'Morning Batch') | id, name, course_class_id(FK→course_classes) |
| student_profiles | The student's profile inside a batch (name, PIN, parent link) | id, name, user_id(FK→users), batch_id(FK→batches), parent_id(FK→users) |
| students | Legacy student record linked to a course directly | id, name, roll_number, parent_phone, fee_status, course_id(FK) |
| topics | Individual syllabus topics inside a course | id, name, is_completed, is_custom, course_id(FK→course_classes) |
| test_records | A mark scored by a student on a test | id, student_id(FK→students), topic_name, marks_obtained, total_marks, test_date |
| class_sessions | A single class that took place on a specific date | id, batch_id(FK→batches), topic_id(FK→topics), date, label, portion_notes, is_final_lesson |
| attendance | Was a student present in a class session? | id, session_id(FK→class_sessions), student_id(FK→student_profiles), is_present |
| fee_ledger | Monthly fee record for one student in one course | id, student_id(FK→users), class_id(FK→course_classes), month_year, amount_due, status |
| exams | An exam created for a batch | id, name, batch_id(FK→batches), total_marks, date |
| exam_sections | Named sections within an exam (for OCR grading) | id, exam_id(FK→exams), name, total_marks |
| scores | A student's score in an exam | id, exam_id(FK→exams), student_id(FK→student_profiles), marks_obtained |
| quizzes | A generated quiz attached to a topic | id, topic_id(FK→topics), title, content(JSON), created_at |
| quiz_attempts | A student's attempt at a quiz | id, quiz_id(FK→quizzes), student_id(FK→student_profiles), score, total_marks |
| homework | A homework assignment for a batch | id, batch_id(FK→batches), title, due_date, file_url |
| homework_status | Did a specific student complete homework? | id, homework_id(FK→homework), student_id(FK→student_profiles), is_completed |
| syllabus_topics | Topic tracker within a DashboardBatch | id, batch_id(FK→dashboard_batches), topic_name, status, planned_hours, taught_hours |
| support_tickets | User-submitted help requests | id, user_id(FK→users), subject, message, status |
| migration_log | Tracks which one-time DB migrations have run | id, migration_key(unique), ran_at |
| master_syllabus | Reference NCERT syllabus by grade+subject | id, grade_level, subject, topic_name |
| plans | Subscription plan definitions (Free/Pro) | id, name, price, tier |
| teacher_codes | 6-character codes for student self-enrolment | id, teacher_id(FK→users), code, created_at |
| ENTITY-RELATIONSHIP DIAGRAM (ERD) — TutorTrack AI |
| --- |
|  |
| ┌─────────────┐   1:N   ┌──────────────────┐   1:N  ┌────────────┐ |
| │    USERS    │────────▶│  COURSE_CLASSES   │───────▶│  BATCHES   │ |
| │  id (PK)   │         │  id (PK)          │        │  id (PK)   │ |
| │  username  │         │  grade_level      │        │  name      │ |
| │  role      │         │  subject          │        │  course_id │ |
| │  is_apprvd │         │  class_code       │        └─────┬──────┘ |
| │  upi_id    │         │  user_id (FK)→USR │              │ |
| │  ai_credits│         │  monthly_fee      │    ┌─────────┼──────────┐ |
| └──────┬──┬──┘         └────────┬──────────┘    │         │          │ |
| │  │                     │ 1:N            ▼         ▼          ▼ |
| │  │           ┌─────────┴────────┐  STUDENT  CLASS_     EXAMS |
| │  │ 1:N       │    ENROLLMENTS   │  PROFILES SESSIONS   (exams) |
| │  └──────────▶│  student_id(FK)  │  (per     (per        id |
| │              │  class_id(FK)    │   batch)   batch)     batch_ |
| │              │  status          │      │       │         id FK |
| │  1:N         └──────────────────┘      │       │           │ |
| │                                         │       │           ▼ |
| └──────────────────┐                      │       ▼        SCORES |
| │                      │  ATTENDANCE    student_ |
| ┌─────────────────────────┴───────┐              │  session_id FK  id FK |
| │           FEE_LEDGER            │              │  student_id FK |
| │  id (PK)                        │              │  is_present |
| │  student_id (FK) → USERS        │              │ |
| │  class_id   (FK) → COURSE_CLASS │   ┌──────────┴───────────┐ |
| │  month_year                     │   │   HOMEWORK           │ |
| │  amount_due                     │   │   batch_id (FK)      │ |
| │  status: unpaid→claimed→cnfrmd  │   │   title / due_date   │ |
| └─────────────────────────────────┘   │   file_url (Supabase)│ |
| └──────────────────────┘ |
| ┌────────────────────┐  ┌──────────────────┐  ┌────────────────────┐ |
| │       TOPICS       │  │      QUIZZES      │  │   QUIZ_ATTEMPTS    │ |
| │  id (PK)           │  │  id (PK)          │  │  quiz_id (FK)      │ |
| │  name              │  │  topic_id (FK)    │  │  student_id (FK)   │ |
| │  is_completed      │  │  title            │  │  score / total     │ |
| │  course_id (FK)    │  │  content (JSON)   │  │  completed_at      │ |
| └────────────────────┘  └──────────────────┘  └────────────────────┘ |
|  |
| Design Choice | Why It Was Made | What Would Break If Changed |
| --- | --- | --- |
| FeeLedger.status uses strings ('unpaid', 'claimed_paid', 'confirmed') | Easy to read in queries and debug in the DB directly | All status comparison code would need rewriting |
| attendance defaults is_present=True | Exception-based attendance: only absences are entered. Faster for tutors. | The logic would flip — tutors would need to mark everyone present manually |
| quiz content stored as JSON column | Flexible question format without a separate questions table | Changing question structure requires a migration of all existing JSON data |
| class_sessions has is_final_lesson flag | When teacher marks session as final, it auto-marks the topic as completed in topics table | Topic completion tracking would break |
| MigrationLog table prevents double-running | Startup code used to re-run migrations on every server restart, corrupting data | Data integrity issues on every deploy |
| UniqueConstraint on (session_id, student_id) in attendance | Prevents duplicate attendance records for same student in same session | Could get duplicate attendance rows from race conditions |
| Step / Component | What Happens (Plain English) |
| --- | --- |
| 1. Teacher enters email + password | POST /signup form submitted. Flask checks email isn't already registered. |
| 2. OTP Generated | Flask generates a 6-digit random OTP. Stores it in the session (NOT in the database). |
| 3. Email Sent | Flask-Mail sends OTP to teacher's email via SMTP (Gmail by default). |
| 4. OTP Verification | Teacher enters OTP on /verify page. Flask checks it against the session value. |
| 5. Account Created | User record created in 'users' table. Role = 'teacher', is_approved = False. |
| 6. Admin Approval Queue | Admin must approve the teacher before they can access the dashboard. A Pending page is shown. |
| 7. First User Auto-Admin | If this is the very first user ever, they skip approval and get role='admin' automatically. |
| Step / Component | What Happens (Plain English) |
| --- | --- |
| 1. User submits /login | Rate limited: 10 requests/minute. Flask looks up the user by email. |
| 2. Password Check | Werkzeug check_password_hash() compares entered password to stored pbkdf2:sha256 hash. |
| 3. Session Fixation Fix | session.clear() is called BEFORE login_user(). This prevents session hijacking. |
| 4. login_user() | Flask-Login sets a signed cookie in the browser. All future requests use this cookie. |
| 5. Role Redirect | admin→/admin/dashboard, teacher→/dashboard, student→/student-home, parent→/parent/dashboard |
| Step / Component | What Happens (Plain English) |
| --- | --- |
| 1. User clicks 'Sign in with Google' | Browser redirected to Google's OAuth consent screen. |
| 2. Google Callback | Google sends auth code to /auth/google/callback on our server. |
| 3. Token Exchange | Authlib exchanges the code for user info (email, name, avatar). |
| 4. Find or Create User | Flask checks if email exists. If not, creates a new user. If exists, logs them in. |
| 5. session.clear() + login_user() | Same session fixation fix as Path B. Cookie is set. |
| Step / Component | What Happens (Plain English) |
| --- | --- |
| 1. /forgot-password (rate limited 5/hr) | User enters email. Flask silently sends a reset email if the account exists. |
| 2. itsdangerous Token | ts.dumps(email, salt='password-reset-salt') creates a signed, 1-hour expiring token. |
| 3. Email Link Sent | Link: /reset-password/<token>. Token contains the email address in encrypted form. |
| 4. Token Verification | ts.loads(token, max_age=3600) decodes and validates. Raises SignatureExpired or BadSignature if bad. |
| 5. New Password Set | Minimum 8 chars enforced. generate_password_hash() stores the new hash. Old token expires. |
| AUTHENTICATION FLOW DIAGRAM |
| --- |
|  |
| User visits site |
| │ |
| ├─── Has session cookie? ──YES──▶ Flask-Login validates cookie |
| │                                        │ |
| │                             User object loaded from DB |
| │                                        │ |
| │                             Route handler executes |
| │ |
| └─── NO ──▶ Redirect to /login |
| │ |
| ┌────────────┼────────────────┐ |
| │            │                │ |
| Email+Pass    Google OAuth    Student PIN |
| │            │          (family_access_code) |
| ▼            ▼                ▼ |
| check_password_  Authlib         PIN hashed check |
| hash() match     token exchange  via Werkzeug |
| │            │                │ |
| └────────────┴────────────────┘ |
| │ |
| session.clear()  ← SECURITY: prevent session fixation |
| login_user(user) ← Flask-Login sets signed cookie |
| │ |
| ┌──────────┼──────────────┐ |
| ▼          ▼              ▼ |
| admin role  teacher role  student/parent role |
| │          │              │ |
| /admin/    /dashboard    /student-home or |
| dashboard              /parent/dashboard |
|  |
| RATE LIMITS: |
| /signup        → 5 per hour   (prevents bot signups) |
| /login         → 10 per minute (prevents brute force) |
| /forgot-passwrd→ 5 per hour   (prevents email flooding) |
| /student-pin   → 5 per 10 min (per family_access_code, not IP) |
| Why session cookies instead of JWT tokens?
JWT tokens are stored in the browser and can't be invalidated until they expire — if a user's account is suspended, a JWT user stays logged in. Flask-Login's session cookies are server-controlled: the server can invalidate a session instantly. This was the right choice for a system with admin-controlled suspension and role changes. |
| --- |
| Route Group | Endpoints | Auth Required | Returns |
| --- | --- | --- | --- |
| Authentication | /signup, /verify, /login, /logout, /forgot-password, /reset-password | No (public) | HTML redirect |
| OAuth | /auth/google, /auth/google/callback | No | HTML redirect |
| Dashboard | /dashboard, /class/<id> | teacher/admin | HTML page |
| Course Management | /create_course, /course/<id>, /delete_course/<id> | teacher | HTML / redirect |
| Batch Management | /add_batch, /edit_batch, /delete_batch | teacher | HTML / redirect |
| Student Management | /add_student, /delete_student, /invite_student | teacher | redirect |
| Attendance | /batch/<id>/create_session, /session/<id>/attendance, /save_attendance | teacher | HTML / JSON |
| AI — Grading | /api/ai/vision-grade (POST) | teacher | JSON {scores: {}} |
| AI — Quiz Gen | /api/quiz/generate (POST) | teacher | JSON {quiz_id, content[]} |
| AI — Insights | /api/ai/student-insight/<id> (GET) | teacher | JSON {insight: text} |
| AI — Reports | /api/v1/reports/dispatch-monthly (POST) | teacher | JSON {success, message} |
| Analytics | /api/analytics/radar/<class_id> (GET) | teacher | JSON {labels[], datasets[]} |
| Fee Ledger | /teacher/ledger, /generate_dues, /confirm_payment, /remind_fee | teacher | HTML / redirect |
| Fee Payment | /fee/claim/<id>, /payment/<id> | student/public | HTML / redirect |
| Quiz | /api/quiz/submit (POST), /quiz/<id> | student | JSON / HTML |
| Quest Map | /api/student/quest-map (GET) | student | JSON {courses[]} |
| Parent | /parent/dashboard, /parent/unlock-insight/<id> | parent | HTML / redirect |
| Admin | /admin/dashboard, /admin/approve-teacher, /admin/change-role | admin | HTML / redirect |
| Settings | /settings (GET/POST), /settings/delete-account | any logged-in | HTML / redirect |
| Upgrade | /upgrade, /topup | any logged-in | HTML / redirect |
| API ENDPOINT MAP — Grouped by Resource |
| --- |
|  |
| AUTH (/auth) |
| ├── GET  /login               → Login page |
| ├── POST /login               → Authenticate user |
| ├── GET  /signup              → Signup page |
| ├── POST /signup              → Create account + send OTP |
| ├── GET  /verify              → OTP entry page |
| ├── POST /verify              → Verify OTP, create user |
| ├── GET  /forgot-password     → Request reset link page |
| ├── POST /forgot-password     → Send reset email [5/hr limit] |
| ├── GET  /reset-password/<t>  → Reset form (validates token) |
| ├── POST /reset-password/<t>  → Save new password |
| ├── GET  /auth/google         → Redirect to Google consent |
| └── GET  /auth/google/callback→ Handle Google response |
|  |
| COURSES (/course, /batch) |
| ├── GET  /dashboard           → List all courses (teacher home) |
| ├── POST /create_course       → Create new course |
| ├── GET  /course/<id>         → Course detail (students, topics) |
| ├── POST /add_batch           → Create batch inside a course |
| └── POST /add_topic           → Add syllabus topic to course |
|  |
| ATTENDANCE (/session, /batch) |
| ├── POST /batch/<id>/create_session → Start a new class session |
| ├── GET  /session/<id>/attendance   → Attendance form |
| ├── POST /session/<id>/attendance   → Save attendance |
| └── POST /save_attendance           → Save with topic + notes |
|  |
| AI ENDPOINTS (/api/ai, /api/quiz) |
| ├── POST /api/ai/vision-grade        → OCR answer sheet |
| ├── GET  /api/ai/student-insight/<id>→ Student performance analysis |
| ├── POST /api/quiz/generate          → Generate 5-question quiz |
| ├── POST /api/quiz/submit            → Score a quiz attempt |
| └── POST /api/v1/reports/dispatch-monthly → Bulk parent emails |
|  |
| FEE LEDGER (/teacher, /fee, /payment) |
| ├── GET  /teacher/ledger        → Fee management dashboard |
| ├── POST /teacher/generate_dues → Create monthly due records |
| ├── POST /teacher/confirm_payment/<id>→ Confirm claimed payment |
| ├── POST /fee/claim/<id>        → Student claims they paid |
| └── GET  /payment/<id>          → UPI QR payment page |
|  |
| ANALYTICS (/api/analytics, /class) |
| ├── GET  /api/analytics/radar/<id>  → Radar chart data (JSON) |
| └── GET  /class/<id>               → 4-tab class detail page |
|  |
| ADMIN (/admin) |
| ├── GET  /admin/dashboard           → Admin control panel |
| ├── POST /admin/approve-teacher     → Approve teacher signup |
| ├── POST /admin/change-role/<id>    → Assign role to user |
| └── POST /admin/suspend/<id>        → Suspend/unsuspend user |
| TEMPLATE INHERITANCE TREE |
| --- |
| base_auth.html          base.html               base_student.html |
| (centered card)         (sidebar + topbar)      (simple shell) |
| │                        │                        │ |
| ┌────┼────┐        ┌──────────┼──────────┐       ┌────┴──────┐ |
| │    │    │        │          │           │       │           │ |
| login signup verify index.html course.html admin  student_   student_ |
| forgot_  reset_ teacher_  class_      _dash  portal.html fees.html |
| pass   pass    ledger    detail      board |
| parent_   settings   upgrade |
| dashboard            _prompt |
| Design Element | How It's Implemented in Code |
| --- | --- |
| Dark background | bg-gray-950 or bg-black on body in base.html |
| Glass effect panels | bg-white/5 backdrop-blur-xl border border-white/10 (Tailwind CSS) |
| Gold accents (Pro page) | Custom hex #D4A017 applied via inline style or arbitrary Tailwind [#D4A017] |
| Sidebar navigation | Fixed-position div in base.html with flex column layout |
| Material Design 3 icons | Google Fonts CDN link + <span class='material-symbols-outlined'> |
| Radar charts | Chart.js loaded via CDN in class_detail.html / parent_dashboard.html |
| PWA installability | manifest.json + sw.js service worker in /static |
| FRONTEND TEMPLATE TREE — Page Components |
| --- |
|  |
| ╔════════════════ base.html (Teacher Dashboard Shell) ══════════╗ |
| ║  [Sidebar]  Home | Classes | Fee Ledger | Settings | Logout   ║ |
| ║  [Topbar]   Greeting | Notifications | User Avatar            ║ |
| ╠════════════════════════════════════════════════════════════════╣ |
| ║                    ↓ Extends this shell ↓                     ║ |
| ╠═══════════════════╦══════════════════╦═════════════════════════╣ |
| ║  index.html        ║ course.html      ║ class_detail.html      ║ |
| ║  [Course Cards]    ║ [Batch Tabs]     ║ [4-Tab Panel]          ║ |
| ║  [KPI Stats Bar]   ║ [Student List]   ║  Tab1: Radar Chart     ║ |
| ║  [Quick Actions]   ║ [Marks Table]    ║  Tab2: Student Roster  ║ |
| ║                    ║ [Topic Checklist]║  Tab3: Schedule        ║ |
| ║                    ║ [AI Insight Btn] ║  Tab4: Attendance      ║ |
| ╠═══════════════════╩══════════════════╩═════════════════════════╣ |
| ║  teacher_ledger.html    admin_dashboard.html                   ║ |
| ║  [Fee Setup Form]       [User List Table]                      ║ |
| ║  [Verification Queue]   [Approvals Tab]                        ║ |
| ║  [Roster Table]         [Role Dropdowns]                       ║ |
| ╚════════════════════════════════════════════════════════════════╝ |
|  |
| ╔════════ base_auth.html ═══════╗  ╔═══ base_student.html ════════╗ |
| ║  login.html                  ║  ║  student_portal.html         ║ |
| ║  signup.html                 ║  ║  [Schedule | Homework | Fees]║ |
| ║  verify.html (OTP)           ║  ║  student_fees.html           ║ |
| ║  forgot_password.html        ║  ║  quiz_view.html              ║ |
| ║  reset_password.html         ║  ║  parent_dashboard.html       ║ |
| ╚══════════════════════════════╝  ╚══════════════════════════════╝ |
|  |
| SHARED JAVASCRIPT UTILITIES (in <script> tags inside templates): |
| apiFetch()   → wrapper for fetch() with CSRF header |
| closeModal() → hide modal overlay |
| clearErrors()→ clear form error highlights |
| showTab()    → show/hide tabs in class_detail.html |
| What is it?
A tutor photographs a student's handwritten answer sheet. AI reads the red-ink marks and returns section scores automatically. |
| --- |
| Step | What Happens | Code / Table Involved |
| --- | --- | --- |
| Trigger | Teacher clicks 'Grade with AI' on the exam page, selects a photo | course.html — JS file input + fetch() |
| Frontend | JS reads the image file, converts to base64 string | FileReader API in browser |
| API Call | POST /api/ai/vision-grade with {image_b64, exam_id} | route vision_grade() in app.py |
| Auth Check | Verify teacher owns the batch containing this exam | Exam.query + batch.course_class.user_id check |
| Gemini Call | gemini_client.models.generate_content(model='gemini-2.5-flash', contents=[prompt, image]) | google.genai SDK, PIL.Image for decoding |
| Prompt | "Read the red-ink marks and return ONLY JSON: {Section A: 12, Section B: 8}" | Structured prompt, no explanation requested |
| Response Parsing | re.search(r'\{.*\}', raw, re.DOTALL) — extract JSON from response text | json.loads() + regex |
| Return | JSON {scores: {Section A: 12, ...}, exam_id: 5} sent back to browser | jsonify() response |
| Display | JS fills in score inputs on the exam form. Teacher reviews and saves. | course.html form update |
| DB Write | Score records written to 'scores' table on form submission | Score model, exam_id + student_id FK |
| What is it?
Teacher clicks 'Generate Quiz' on any topic. Gemini creates 5 multiple-choice questions. Students can take the quiz and get instant feedback. |
| --- |
| Step | What Happens | Code / Table Involved |
| --- | --- | --- |
| Trigger | POST /api/quiz/generate with {topic_id, topic_name, grade_level} | Teacher clicks button on course.html |
| Gemini Call | Prompt: 'Generate 5 MCQ questions for [topic] Grade [X]. Return only JSON array.' | gemini_client.models.generate_content() |
| JSON Parsing | Strip markdown fences (```json), parse JSON array of question objects | json.loads() + regex cleanup |
| DB Write | New Quiz record created: topic_id FK, content=parsed JSON array | Quiz model, quizzes table |
| Student Takes Quiz | GET /quiz/<id> renders quiz_view.html with questions from Quiz.content | Jinja2 loop over JSON questions |
| Submit Quiz | POST /api/quiz/submit with {quiz_id, answers[]}. Score compared to quiz.content[i]['answer'] | QuizAttempt model, quiz_attempts table |
| Quest Map Update | QuizAttempt count for a topic changes the topic's status in quest map API | GET /api/student/quest-map recalculates |
| What is it?
Teacher dispatches monthly AI-drafted report emails to all parents. Each email is personalised with the student's actual attendance rate and quiz scores. |
| --- |
| Step | What Happens | Table Involved |
| --- | --- | --- |
| Trigger | POST /api/v1/reports/dispatch-monthly (teacher initiates) | Teacher only — role check |
| Data Collection | For each student: count attendance records (present vs total), average quiz scores | attendance + quiz_attempts tables |
| Gemini Prompt | 'Write a 2-3 sentence AI narrative for [name]. Attendance: X%. Avg quiz: Y%. Suggest one focus area.' | gemini_client.generate_content() |
| Fallback | If Gemini fails: 'Showing great progress. Focus on consistent practice.' | Default string, no crash |
| Email Send | send_smart_email() called with 'homework_assigned' template, AI narrative as description | Flask-Mail → SMTP |
| Recipient | student.parent.username (parent email) or fallback synthetic address | student_profiles + users tables |
| What is it?
The student portal shows a visual map of all syllabus topics. Topics go from 'Locked' to 'Unlocked' (when taught) to 'Completed' (when quiz passed). |
| --- |
| Step | What Happens | Code Involved |
| --- | --- | --- |
| Page Load | GET /api/student/quest-map returns JSON with topic statuses for all enrolled courses | student_profiles + enrollments + topics |
| Status Logic | 'completed' if QuizAttempt exists for that topic's quiz; 'unlocked' if topic.is_completed==True; else 'locked' | QuizAttempt query + Topic.is_completed flag |
| Visual Rendering | JS in student_portal.html draws topic cards with lock/unlock/star icons | Tailwind CSS + vanilla JS |
| Gamification | Stars shown for completed topics, progress percentage shown for each course | Calculated in the API route |
| What is it?
A 4-tab page per class showing: radar chart of exam averages, student roster, class schedule, and attendance records. |
| --- |
| Tab | Data Source | Visualisation |
| --- | --- | --- |
| Overview (Radar Chart) | GET /api/analytics/radar/<class_id> → avg exam score % per exam across all batches | Chart.js RadarController in class_detail.html |
| Students | StudentProfile.query.filter_by(batch_id=...) for all batches in class | Table with name, attendance rate, quiz count |
| Schedule | ClassSchedule.query + ClassSession.query for upcoming and past sessions | Timeline / card list |
| Attendance | Attendance records grouped by session_id, showing present/absent per student | Grid table — date rows, student columns |
| What is it?
Exception-based: all students are marked present by default. Teacher only unchecks the absent students. 10x faster than marking everyone manually. |
| --- |
| Step | What Happens | Code / Table |
| --- | --- | --- |
| Create Session | POST /batch/<id>/create_session — creates ClassSession record with today's date | ClassSession model |
| Attendance Form | GET /session/<id>/attendance — shows all students in batch with checkboxes (all pre-checked) | take_attendance.html |
| Save | POST — request.form.getlist('present') gives IDs of checked students. Unchecked = absent. | Attendance model — is_present per student |
| Topic Tagging | Teacher can also select which topic was taught and add portion notes | ClassSession.topic_id + portion_notes |
| Final Lesson Flag | If 'is_final_lesson' checked, topic.is_completed = True automatically | Topic model update |
| Batch Reset | POST /batch/reset/<id> — wipes all sessions and resets topic completion for new year | Cascade delete + Topic UPDATE |
| What is it?
Monthly fee tracking with a 3-step payment workflow: unpaid → claimed_paid → confirmed. UPI QR code generation built in. |
| --- |
| Step | Actor | What Happens | DB Change |
| --- | --- | --- | --- |
| Setup | Teacher | Saves UPI ID and monthly fee amount per course | users.upi_id, course_classes.monthly_fee |
| Generate Dues | Teacher | POST /teacher/generate_dues — creates one FeeLedger row per approved enrollment | FeeLedger status='unpaid' created |
| View Dues | Student | Student sees outstanding fees in /student-fees | FeeLedger query by student_id |
| Pay via UPI | Student | GET /payment/<id> — shows UPI QR code. Student pays on their UPI app. | No DB change yet |
| Claim Payment | Student | POST /fee/claim/<id> — student marks they've paid | FeeLedger status → 'claimed_paid' |
| Verify Queue | Teacher | Teacher sees all 'claimed_paid' records in verification tab | FeeLedger query by status |
| Confirm | Teacher | POST /teacher/confirm_payment/<id> — validates it was actually paid | FeeLedger status → 'confirmed' |
| Reminder Email | Teacher | POST /fee/remind/<id> — sends email with payment link to parent | Flask-Mail → SMTP |
| What is it?
Four different user types: admin, teacher, student, parent. Each sees a completely different dashboard and can only do actions their role permits. |
| --- |
| Role | How Assigned | What They Can Access | Key Restriction |
| --- | --- | --- | --- |
| admin | First-ever user auto-promoted; or manually by superadmin | All dashboards, user management, role changes, suspension | None — full power |
| teacher | Signup + admin approval required | Own courses, attendance, fee ledger, AI insights | Cannot see other teachers' data |
| student | Signup or teacher-created PIN profile | Own portal: homework, schedule, fees, quizzes, quest map | Cannot see other students' data |
| parent | Signup and link to child profile | Child's attendance, scores, syllabus coverage, AI narrative | Paywall for 'Deep Insight' feature |
| What is it?
When a teacher creates a batch for Grade X Maths/Science, the system automatically populates all official NCERT chapter names as topics — no manual entry needed. |
| --- |
| Security Feature | Implementation | What It Prevents |
| --- | --- | --- |
| CSRF Protection | Flask-WTF CSRFProtect — hidden csrf_token() in every POST form | Cross-site request forgery attacks |
| Password Hashing | Werkzeug generate_password_hash (pbkdf2:sha256 + salt) | Plain-text password storage |
| Session Fixation Fix | session.clear() before login_user() | Attacker reusing a pre-login session ID |
| Rate Limiting | Flask-Limiter: 10/min login, 5/hr signup, 5/10min student PIN (per family code) | Brute-force and spam attacks |
| Email Enumeration Prevention | Forgot-password always shows same message whether email exists or not | Discovering which emails are registered |
| Timed Password Reset Tokens | itsdangerous URLSafeTimedSerializer, 1-hour expiry | Stale reset links being reused |
| HTTPS Enforcement | SESSION_COOKIE_SECURE=True in production (when DATABASE_URL set) | Cookie theft over HTTP |
| Proxy Headers | ProxyFix middleware (x_for=1, x_proto=1) | IP spoofing / rate limit bypass via proxy |
| Debug Mode Guard | FLASK_DEBUG env var controls debug mode (not hardcoded) | Sensitive error info in production |
| Fee State Machine | Confirm payment only works if status=='claimed_paid', not 'unpaid' | Teachers bypassing the payment audit trail |
| OTP Leak Prevention | OTP not logged to server output; only stored in session temporarily | OTP interception from server logs |
| AI Feature | Trigger | Model Used | Input | Output | Fallback if API Fails |
| --- | --- | --- | --- | --- | --- |
| Vision Grading (OCR) | Teacher uploads answer sheet photo | gemini-2.5-flash (vision) | base64 image + exam section names | JSON: {Section A: 12, Section B: 8} | Returns error JSON, teacher enters marks manually |
| Quiz Generation | Teacher clicks 'Generate Quiz' on a topic | gemini-2.5-flash (text) | Topic name + grade level | JSON array of 5 MCQ questions with answers | Returns 500 error, teacher creates quiz manually |
| Student Insight | Teacher clicks 'AI Insight' per student | gemini-2.5-flash (text) | Student name + last 5 test scores | 1 paragraph analysis + 1 teaching suggestion | 'No insight available' message displayed |
| Parent Report (Monthly) | Teacher dispatches monthly reports | gemini-2.5-flash (text) | Student name + attendance% + quiz avg% | 2-3 sentence personalised narrative | Default generic message still sent in email |
| Parent Dashboard Narrative | Parent views child's dashboard | gemini-2.5-flash (text) | Student name + syllabus% + attendance% | 1-sentence progress summary | Default: '[Name] is making steady progress...' |
| Why Temperature 0.3-0.4?
Temperature controls how 'creative' the AI is. 0 = always the same answer. 1 = very random. For quiz generation and reports, 0.3-0.4 gives structured, consistent responses without being completely robotic. For OCR (vision grading), a lower temperature would be even better to ensure deterministic JSON output. |
| --- |
| AI INTEGRATION FLOW — All 4 Gemini Call Types |
| --- |
|  |
| ┌─────────────────────────────────────────────────────────────────┐ |
| │                    TutorTrack Flask Server                      │ |
| │                                                                 │ |
| │  gemini_client = genai.Client(api_key=GEMINI_API_KEY)          │ |
| │                                                                 │ |
| │   ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐   │ |
| │   │ Vision Grade │  │ Quiz Generate│  │ Student Insight  │   │ |
| │   │ /api/ai/     │  │ /api/quiz/   │  │ /api/ai/student- │   │ |
| │   │ vision-grade │  │ generate     │  │ insight/<id>     │   │ |
| │   └──────┬───────┘  └──────┬───────┘  └────────┬─────────┘   │ |
| │          │                 │                    │              │ |
| │          └─────────────────┼────────────────────┘              │ |
| │                            │                                   │ |
| │              gemini_client.models.generate_content(            │ |
| │                  model='gemini-2.5-flash',                     │ |
| │                  contents=[prompt, image?],                    │ |
| │                  config=GenerateContentConfig(temperature=0.4) │ |
| │              )                                                  │ |
| │                            │                                   │ |
| └────────────────────────────┼───────────────────────────────────┘ |
| │ HTTPS to Google APIs |
| ┌────────────────────────────┼───────────────────────────────────┐ |
| │            GOOGLE GEMINI 2.5 FLASH / PRO                       │ |
| │                            │                                   │ |
| │  Vision input: image bytes + text prompt                       │ |
| │  Text input:   prompt string only                              │ |
| │                                                                │ |
| │  Returns: response.text  (always a string)                    │ |
| └────────────────────────────┬───────────────────────────────────┘ |
| │ |
| ┌────────────────────────────┴───────────────────────────────────┐ |
| │              RESPONSE HANDLING                                  │ |
| │                                                                 │ |
| │  Vision Grading: re.search(r'\{.*\}', raw) → json.loads()    │ |
| │  Quiz Generate:  raw.replace('```json','').strip() → loads()   │ |
| │  Insight/Report: response.text.strip() → return as-is string   │ |
| │                                                                 │ |
| │  ALL WRAPPED IN try/except:                                    │ |
| │    except Exception as e: return fallback_message              │ |
| └─────────────────────────────────────────────────────────────────┘ |
| VISION GRADING DATA FLOW — Click to Database |
| --- |
|  |
| BROWSER (Teacher's Device) |
| │ |
| ├─[1]─ Teacher clicks 'Grade with AI' button on course.html |
| │       Teacher selects photo file from device |
| │ |
| ├─[2]─ JavaScript: FileReader.readAsDataURL(file) |
| │       → converts image to base64 string (e.g. '/9j/4AAQSkZJRg...') |
| │ |
| ├─[3]─ fetch('POST /api/ai/vision-grade', { |
| │           body: JSON.stringify({ |
| │             image_b64: '<base64 string>', |
| │             exam_id: 42 |
| │           }) |
| │       }) |
| │ |
| └─────────────────────────────────────────────────────────────────▶ |
|  |
| FLASK SERVER (app.py — vision_grade route) |
| │ |
| ├─[4]─ @login_required check ✓  (Flask-Login cookie) |
| ├─[5]─ Exam.query.get_or_404(42)  → find exam in DB |
| ├─[6]─ batch.course_class.user_id == current_user.id  → ownership ✓ |
| ├─[7]─ ExamSection.query.filter_by(exam_id=42) → get section names |
| │       → 'Section A (20 marks), Section B (30 marks)' |
| ├─[8]─ base64.b64decode(image_b64) → raw bytes |
| │       PIL.Image.open(BytesIO(bytes)) → PIL Image object |
| │ |
| ├─[9]─ Build prompt: |
| │       'This is a student answer sheet for exam [name] |
| │        Sections: Section A (20 marks), Section B (30 marks) |
| │        Read the red-ink marks and return ONLY a JSON object |
| │        mapping section name to marks awarded. |
| │        Example: {Section A: 12, Section B: 8}. No explanation.' |
| │ |
| └─────────────────────────────────────────────────────────────────▶ |
|  |
| GOOGLE GEMINI API |
| │ |
| ├─[10]─ Receives: text prompt + PIL Image object (multimodal) |
| ├─[11]─ Vision model analyses image, detects written numbers |
| └─[12]─ Returns: '{"Section A": 17, "Section B": 24}' |
|  |
| FLASK SERVER (response handling) |
| │ |
| ├─[13]─ raw = response.text.strip() |
| ├─[14]─ json_match = re.search(r'\{.*\}', raw, re.DOTALL) |
| ├─[15]─ scores_detected = json.loads(json_match.group()) |
| └─[16]─ return jsonify({'scores': scores_detected, 'exam_id': 42}) |
|  |
| BROWSER (back in the teacher's browser) |
| │ |
| ├─[17]─ .then(data => { fill score inputs with data.scores values }) |
| ├─[18]─ Teacher reviews the AI-detected scores, corrects if needed |
| └─[19]─ Teacher saves form → POST → Score records written to DB |
|  |
| FEATURE DEPENDENCY MAP — Build Order |
| --- |
|  |
| FOUNDATION LAYER (must exist first) |
| ┌──────────────┐   ┌──────────────┐   ┌────────────────────┐ |
| │  User Auth   │   │  Admin       │   │  Course / Class    │ |
| │  (signup /   │──▶│  Approval    │──▶│  Creation          │ |
| │   login)     │   │  Queue       │   │  (teacher flow)    │ |
| └──────────────┘   └──────────────┘   └────────┬───────────┘ |
| │ |
| ┌──────────────────────┼───────────────┐ |
| ▼                      ▼               ▼ |
| DATA LAYER         ┌─────────────┐    ┌──────────────┐  ┌────────────┐ |
| │  Batch &    │    │  NCERT Topic │  │ Student    │ |
| │  Student    │    │  Seeding     │  │ Enrolment  │ |
| │  Management │    │  (auto from  │  │ (code-     │ |
| └──────┬──────┘    │  ncert_data) │  │ based)     │ |
| │           └──────┬───────┘  └────────────┘ |
| │                  │ |
| ┌─────────────────┼──────────────────┤ |
| ▼                 ▼                  ▼ |
| OPERATION LAYER    ┌─────────────┐  ┌───────────────┐ |
| │  Attendance │  │  Exam /       │ |
| │  Engine     │  │  Marks Entry  │ |
| └──────┬──────┘  └───────┬───────┘ |
| │                  │ |
| ┌─────────────────┘                  │ |
| ▼                                     ▼ |
| AI LAYER           ┌─────────────┐  ┌────────────────┐ |
| │  AI Student │  │ Vision Grading │ |
| │  Insight    │  │ (OCR)          │ |
| └──────┬──────┘  └────────────────┘ |
| │ |
| ┌─────────────────┼──────────────────────────┐ |
| ▼                 ▼                           ▼ |
| ENGAGEMENT         ┌─────────────┐  ┌─────────────┐ ┌────────────┐ |
| │ Quiz Engine │  │ Quest Maps  │ │ Parent     │ |
| │ (AI gen +   │  │ (depends on │ │ Reports    │ |
| │  scoring)   │  │  quizzes +  │ │ (AI email  │ |
| └─────────────┘  │  attendance)│ │  dispatch) │ |
| └─────────────┘ └────────────┘ |
|  |
| FINANCE LAYER      ┌──────────────────────────────────────────────┐ |
| │ Fee Ledger (needs: course + student enrolment)│ |
| └──────────────────────────────────────────────┘ |
|  |
| Component | Where It Runs | Configuration |
| --- | --- | --- |
| Web Server | Render.com Web Service | gunicorn app:app — 4 workers, 120s timeout (gunicorn_config.py) |
| Database (prod) | Supabase (PostgreSQL) | DATABASE_URL env var — auto-detected by SQLAlchemy |
| Database (dev) | Local filesystem (SQLite) | instance/tutortrack.db — created on first run |
| File Storage | Supabase Storage Bucket | 'homework-materials' bucket — private, accessed via Supabase SDK |
| Email | Gmail SMTP | MAIL_SERVER=smtp.gmail.com, port 587, TLS |
| AI | Google Cloud (Gemini API) | GEMINI_API_KEY env var, no self-hosted model |
| OAuth | Google Cloud Console | GOOGLE_CLIENT_ID + GOOGLE_CLIENT_SECRET env vars |
| PWA | Static files on Render | /static/manifest.json + /static/sw.js |
| CI/CD | Render GitHub Auto-Deploy | Push to main → Render rebuilds automatically |
| Variable | Required? | What It Controls |
| --- | --- | --- |
| FLASK_SECRET_KEY | YES | Signs session cookies, CSRF tokens, and password reset links |
| GEMINI_API_KEY | YES | All AI features (vision grading, quiz gen, insights, reports) |
| DATABASE_URL | YES (prod) | PostgreSQL connection string. If absent, falls back to SQLite. |
| SUPABASE_URL | Optional | File storage for homework uploads |
| SUPABASE_SERVICE_KEY | Optional | Supabase admin access for storage + auth backup |
| MAIL_SERVER | Optional | SMTP server. Defaults to smtp.gmail.com |
| MAIL_USERNAME | Optional | Email account for sending OTPs and reports |
| MAIL_PASSWORD | Optional | SMTP app password (not regular Gmail password) |
| GOOGLE_CLIENT_ID | Optional | Google OAuth — Sign in with Google feature |
| GOOGLE_CLIENT_SECRET | Optional | Google OAuth secret |
| MASTER_SETUP_TOKEN | Optional | One-time token to grant superadmin to first user |
| FLASK_DEBUG | NO (keep False) | Debug mode. Never True in production — shows stack traces. |
| Decision: Use Flask 3 (not FastAPI)
There is a fastapi-archive/ folder in the repo — proof that FastAPI was tried and abandoned. Flask was chosen because: (a) Flask-Login gives session auth in one decorator, (b) Jinja2 server-rendered HTML removes the need for a separate React frontend build system, (c) Flask-SQLAlchemy ORM is simpler for monolith patterns. FastAPI is better for pure JSON APIs with async performance needs — not for a tutor management app where full-page HTML rendering is the primary delivery mechanism. |
| --- |
| Decision: Supabase (PostgreSQL) over Firebase (Firestore)
The FastAPI archive used Firebase (Firestore). Supabase was chosen for the final version because: (a) Supabase is PostgreSQL — standard SQL, relational, foreign keys work as expected; (b) Flask-SQLAlchemy can use the same models for both SQLite (dev) and PostgreSQL (prod) with zero code change; (c) Supabase Storage provides a file bucket for homework uploads. Trade-off: Supabase has a free tier limit — at scale, PostgreSQL costs more than Firebase's per-read pricing for read-heavy workloads. |
| --- |
| Decision: Single app.py monolith
All models, routes, and business logic in one file. This is 100% the right call for an MVP / early product. Benefits: (a) One file to deploy, (b) No inter-service communication overhead, (c) Easier to debug, (d) One database connection. Trade-off accepted: app.py will become hard to navigate as it grows past ~3000 lines. Future refactor: split into blueprints (auth_bp, course_bp, fee_bp, ai_bp). |
| --- |
| Decision: Jinja2 templates over React
The fastapi-archive contains a Next.js frontend that was built and then discarded. Jinja2 was chosen because: (a) Zero build step — no npm, no webpack, no next build; (b) Pages work without JavaScript for core flows; (c) Much faster iteration speed; (d) No CORS configuration needed. Trade-off accepted: Dynamic UI interactions (quiz, attendance) need vanilla JS fetch() instead of React state management. This works fine for the current scale. |
| --- |
| Decision: Flask-Login session cookies, not JWT
JWT tokens in the browser (localStorage) can't be invalidated until expiry — dangerous for a system with admin-controlled user suspension. Flask-Login session cookies are server-controlled: the server can kill any session instantly when an admin suspends an account. Trade-off accepted: Sessions are stateful — the server must store session data. At scale (millions of users), sessions need Redis. For current scale (hundreds/thousands), server-side sessions are fine. |
| --- |
| Decision: Mark all-present by default, teacher unchecks absences
Traditional attendance: teacher marks each student as present or absent. Exception-based: everyone is present by default, teacher only marks the absentees. For a class of 30 where 29 usually attend, this saves 29 clicks per session — down to 1. The attendance table stores is_present=True/False. On form submission, request.form.getlist('present') returns only the checked IDs — anyone not in that list is marked absent. |
| --- |
| What | Convention | Example |
| --- | --- | --- |
| URL routes | snake_case, resource-based | /teacher/ledger, /api/ai/vision-grade |
| Python functions | snake_case verbs | generate_dues(), confirm_payment(), send_reset_email() |
| HTML templates | snake_case nouns | teacher_ledger.html, class_detail.html |
| DB model classes | PascalCase singular | CourseClass, FeeLedger, StudentProfile |
| DB table names | snake_case plural | course_classes, fee_ledger, student_profiles |
| JS functions | camelCase verbs | apiFetch(), closeModal(), showTab() |
| CSS classes | Tailwind utility | bg-white/5 backdrop-blur-xl border-white/10 |
| Things That Feel 'Hacky' — Honest Assessment
1. One giant app.py: Works now, will hurt at 5000 lines. Solution: Flask Blueprints. 2. OTP stored in Flask session (not DB): Fine for single-server, breaks with multiple Gunicorn workers if sessions aren't shared. Solution: Store OTP in DB with expiry. 3. NCERT data in a Python file (ncert_data.py): Static dictionary, can't be updated without code deploy. Solution: Admin UI to manage curriculum DB table. 4. No background job queue: Monthly report emails sent synchronously in the request. For 100+ students, this will timeout. Solution: Celery + Redis. |
| --- |
| Method | Endpoint | Auth | Rate Limit | Request Body / Params | Response |
| --- | --- | --- | --- | --- | --- |
| GET | /login | No | - | - | HTML: login page |
| POST | /login | No | 10/min | email, password, csrf_token | Redirect to role dashboard |
| GET | /signup | No | - | - | HTML: signup page |
| POST | /signup | No | 5/hr | email, password, confirm_password, csrf_token | Redirect to /verify |
| GET | /verify | No | - | - | HTML: OTP entry page |
| POST | /verify | No | - | otp, csrf_token | Redirect to dashboard or pending |
| GET | /logout | Yes | - | - | Redirect to /login |
| GET | /forgot-password | No | - | - | HTML: forgot password page |
| POST | /forgot-password | No | 5/hr | email, csrf_token | Redirect with flash msg |
| GET | /reset-password/<token> | No | - | - | HTML: reset form or redirect |
| POST | /reset-password/<token> | No | - | password, confirm_password, csrf_token | Redirect to /login |
| GET | /auth/google | No | - | - | Redirect to Google OAuth |
| GET | /auth/google/callback | No | - | code (from Google) | Redirect to dashboard |
| GET | /dashboard | teacher/admin | - | - | HTML: course list dashboard |
| POST | /create_course | teacher | - | grade_level, subject, csrf_token | Redirect to dashboard |
| GET | /course/<id> | teacher | - | - | HTML: course detail page |
| POST | /add_batch | teacher | - | name, course_id, csrf_token | Redirect to course |
| POST | /add_topic | teacher | - | name, course_id, csrf_token | Redirect to course |
| POST | /add_marks | teacher | - | student_id, marks, total, date, csrf_token | Redirect to course |
| POST | /batch/<id>/create_session | teacher | - | session_date, label, csrf_token | Redirect to attendance form |
| GET | /session/<id>/attendance | teacher | - | - | HTML: attendance form |
| POST | /session/<id>/attendance | teacher | - | present[] (list), csrf_token | Redirect to course |
| POST | /save_attendance | teacher | - | session_id, topic_id, portion_notes, is_final_lesson (JSON) | JSON: {success} |
| POST | /api/ai/vision-grade | teacher | - | JSON: {image_b64, exam_id} | JSON: {scores: {}, exam_id} |
| GET | /api/ai/student-insight/<id> | teacher | - | - | JSON: {insight: text} |
| POST | /api/quiz/generate | teacher | - | JSON: {topic_id, topic_name, grade_level} | JSON: {quiz_id, content[]} |
| POST | /api/quiz/submit | student | - | JSON: {quiz_id, answers[]} | JSON: {success, score, total} |
| GET | /quiz/<id> | student | - | - | HTML: quiz page |
| GET | /api/student/quest-map | student | - | - | JSON: {courses: [{topics[]}]} |
| POST | /api/v1/reports/dispatch-monthly | teacher | - | JSON: {students: [{id, remark}]} | JSON: {success, message} |
| GET | /api/analytics/radar/<class_id> | teacher | - | - | JSON: {labels[], datasets[]} |
| GET | /class/<class_id> | teacher | - | - | HTML: 4-tab class detail page |
| GET | /teacher/ledger | teacher | - | - | HTML: fee management page |
| POST | /teacher/generate_dues | teacher | - | class_id, csrf_token | Redirect to ledger |
| POST | /teacher/confirm_payment/<id> | teacher | - | csrf_token | Redirect to ledger |
| POST | /teacher/save_fee_settings | teacher | - | upi_id, class_id, monthly_fee, csrf_token | Redirect to ledger |
| POST | /fee/claim/<id> | student | - | csrf_token | Redirect to student fees |
| GET | /payment/<id> | public | - | - | HTML: UPI QR payment page |
| POST | /fee/remind/<id> | teacher | - | csrf_token | Redirect to ledger |
| GET | /parent/dashboard | parent/admin | - | - | HTML: parent dashboard |
| POST | /parent/unlock-insight/<id> | parent | - | csrf_token | Redirect to parent dashboard |
| GET | /admin/dashboard | admin | - | - | HTML: admin control panel |
| POST | /admin/approve-teacher/<id> | admin | - | csrf_token | Redirect to admin dashboard |
| POST | /admin/change-role/<id> | admin | - | role, csrf_token | Redirect to admin dashboard |
| POST | /admin/suspend/<id> | admin | - | csrf_token | Redirect to admin dashboard |
| GET/POST | /settings | any | - | display_name, institute_name, csrf_token | HTML or redirect |
| POST | /settings/delete-account | any | - | password, csrf_token | Redirect to /login |
| GET | /upgrade | any | - | - | HTML: Pro plan upgrade page |
| POST | /topup | any | - | csrf_token | Redirect to dashboard (+50 credits) |
| GET | /student-home | student PIN | - | session[student_profile_id] | HTML: student home |
| GET | /student-fees | student | - | - | HTML: student fee dues |
| Column | Type | Nullable | Default | Description |
| --- | --- | --- | --- | --- |
| id | INTEGER | No | auto | Primary key |
| username | VARCHAR(150) | No | - | Email address — used as login ID |
| password_hash | VARCHAR(256) | Yes | NULL | pbkdf2:sha256 hashed password |
| role | VARCHAR(20) | No | 'teacher' | admin / teacher / student / parent |
| is_approved | BOOLEAN | No | False | Must be True before teacher can access dashboard |
| is_suspended | BOOLEAN | No | False | If True, user cannot log in |
| is_superadmin | BOOLEAN | No | False | Can grant superadmin to others |
| display_name | VARCHAR(150) | Yes | NULL | Optional friendly name |
| institute_name | VARCHAR(200) | Yes | NULL | For future enterprise grouping |
| upi_id | VARCHAR(100) | Yes | NULL | Teacher's UPI ID for fee collection |
| ai_credits | INTEGER | No | 10 | Remaining AI feature credits |
| subscription_tier | VARCHAR(20) | No | 'free' | free / pro — controls AI model quality |
| otp | VARCHAR(10) | Yes | NULL | Temporary OTP during signup (cleared after verify) |
| google_id | VARCHAR(200) | Yes | NULL | Google account ID for OAuth users |
| created_at | DATETIME | No | utcnow() | Account creation timestamp |
| Column | Type | Nullable | Notes |
| --- | --- | --- | --- |
| id | INTEGER | No | Primary key |
| grade_level | INTEGER | No | 1-12 — NCERT grade |
| subject | VARCHAR(100) | No | e.g. 'Mathematics', 'Science' |
| class_code | VARCHAR(6) | Yes | Unique 6-char invite code for students |
| user_id | INTEGER FK | No | → users.id — the owning teacher |
| monthly_fee | INTEGER | No | Default 0. Fee in rupees for this course. |
| Column | Type | Notes |
| --- | --- | --- |
| id | INTEGER | Primary key |
| student_id | INTEGER FK | → users.id (the student/parent user) |
| class_id | INTEGER FK | → course_classes.id |
| month_year | VARCHAR(20) | e.g. 'April 2026' — text format |
| amount_due | INTEGER | In rupees. Copied from course.monthly_fee at generation time. |
| status | VARCHAR(20) | 'unpaid' → 'claimed_paid' → 'confirmed' (state machine) |
| created_at | DATETIME | UTC timestamp of due generation |
| Column | Type | Notes |
| --- | --- | --- |
| id | INTEGER | Primary key |
| session_id | INTEGER FK | → class_sessions.id |
| student_id | INTEGER FK | → student_profiles.id |
| is_present | BOOLEAN | Default True — exception-based model |
| UNIQUE | CONSTRAINT | (session_id, student_id) — prevents duplicate attendance rows |
| Column | Type | Notes |
| --- | --- | --- |
| id | INTEGER | Primary key |
| topic_id | INTEGER FK | → topics.id |
| title | VARCHAR(200) | Quiz display name |
| content | JSON | Array of question objects: [{question, options[], answer, explanation}] |
| created_at | DATETIME | UTC creation timestamp |
| Column | Type | Nullable | Default | Description |
| --- | --- | --- | --- | --- |
| id | INTEGER | No | auto | Primary key |
| user_id | INTEGER | No | - | Foreign key to users.id (Teacher) |
| plan_id | INTEGER | No | - | Foreign key to plans.id |
| status | VARCHAR(50) | No | 'trialing' | Subscription status (trialing, active, past_due, canceled) |
| trial_start | DATETIME | Yes | NULL | Start timestamp of the 90-day trial |
| trial_end | DATETIME | Yes | NULL | End timestamp of the trial period |
| current_period_start | DATETIME | Yes | NULL | Start of the current billing cycle |
| current_period_end | DATETIME | Yes | NULL | End of the current billing cycle (invoice generated here) |
| created_at | DATETIME | No | CURRENT_TIMESTAMP | Creation timestamp |
| Package | Version | Purpose |
| --- | --- | --- |
| Flask | >=3.0.0 | Core web framework — routing, templates, request handling |
| Flask-Login | >=0.6.3 | Session-based user authentication and @login_required decorator |
| Flask-SQLAlchemy | >=3.1.1 | ORM — Python classes become database tables |
| Flask-Migrate | >=4.0.0 | Database schema version control (Alembic under the hood) |
| Flask-Mail | >=0.10.0 | SMTP email sending — OTPs, fee reminders, password resets |
| Flask-WTF | >=1.2.0 | CSRF protection — generates and validates csrf_token() in forms |
| Flask-Limiter | >=3.5.0 | Rate limiting — prevents brute force on login/signup endpoints |
| Werkzeug | >=3.0.0 | Password hashing (generate_password_hash / check_password_hash) |
| itsdangerous | >=2.1.0 | Cryptographic token signing for password reset links |
| google-genai | >=0.5.0 | Google Gemini AI SDK — vision grading, quiz gen, insights |
| Authlib | >=1.3.0 | Google OAuth 2.0 (Sign in with Google) integration |
| psycopg2-binary | >=2.9.0 | PostgreSQL database adapter for production |
| python-dotenv | >=1.0.0 | Loads .env file into environment variables |
| gunicorn | >=22.0.0 | Production WSGI server — 4 workers in gunicorn_config.py |
| Pillow | >=10.0.0 | PIL.Image — decodes base64 image bytes for Gemini vision |
| pytz | >=2024.1 | IST timezone support for date/time display |
| supabase | latest | Supabase SDK — file storage and auth recovery emails |
| requests | >=2.31.0 | HTTP client — used in OAuth token exchange |
| matplotlib | >=3.8.0 | Server-side chart generation (if used) |
| DEPENDENCY CHAIN — How Libraries Connect |
| --- |
| .env file |
| (FLASK_SECRET_KEY, GEMINI_API_KEY, DATABASE_URL, MAIL_*) |
| │ |
| ▼ |
| python-dotenv → loads into os.environ |
| │ |
| ├─▶ Flask (core app object) |
| │       ├─▶ Flask-Login (session auth, @login_required) |
| │       ├─▶ Flask-WTF (CSRF protection on all POSTs) |
| │       ├─▶ Flask-Limiter (rate limiting per IP/key) |
| │       └─▶ Werkzeug (ProxyFix, password hash) |
| │ |
| ├─▶ Flask-SQLAlchemy → psycopg2 (PostgreSQL) or SQLite |
| │       └─▶ Flask-Migrate (Alembic — schema versioning) |
| │ |
| ├─▶ Flask-Mail → SMTP server (Gmail/other) |
| │       └─▶ itsdangerous (signs password reset tokens) |
| │ |
| ├─▶ google-genai → Google Gemini API |
| │       └─▶ Pillow (PIL.Image — for vision grading decoding) |
| │ |
| ├─▶ Authlib → Google OAuth 2.0 endpoints |
| │ |
| └─▶ supabase → Supabase Storage (file uploads) |
|  |
| PRODUCTION: gunicorn app:app → 4 workers → Render.com |
| Final Note: What To Do Next
After reading this document, the three highest-value improvements to make are: (1) Split app.py into Flask Blueprints — one per feature area. (2) Move email sending to a background queue (Celery + Redis) so monthly reports don't block requests. (3) Write automated tests for the authentication flow and fee state machine — these are the most critical paths and the most likely to break silently. |
| --- |