# Graph Report - .  (2026-05-17)

## Corpus Check
- 76 files · ~50,214 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 755 nodes · 1141 edges · 72 communities detected
- Extraction: 77% EXTRACTED · 14% INFERRED · 0% AMBIGUOUS · INFERRED: 159 edges (avg confidence: 0.64)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- [[_COMMUNITY_app.py|app.py]]
- [[_COMMUNITY_Service layer modules.|Service layer modules.]]
- [[_COMMUNITY_base.html|base.html]]
- [[_COMMUNITY_ai_service.py|ai_service.py]]
- [[_COMMUNITY_helpers.py|helpers.py]]
- [[_COMMUNITY_Class Management Ledger|Class Management Ledger]]
- [[_COMMUNITY_TutorTrack AI Platform|TutorTrack AI Platform]]
- [[_COMMUNITY_test_auth_routes.py|test_auth_routes.py]]
- [[_COMMUNITY_test|test]]
- [[_COMMUNITY_TutorTrackOrchestrator|TutorTrackOrchestrator]]
- [[_COMMUNITY_User Model|User Model]]
- [[_COMMUNITY_admin_dashboard.html|admin_dashboard.html]]
- [[_COMMUNITY_api_create_batch()|api_create_batch()]]
- [[_COMMUNITY_Student Portal UI Design|Student Portal UI Design]]
- [[_COMMUNITY_StudentProfile|StudentProfile]]
- [[_COMMUNITY_get_ai_service_config()|get_ai_service_config()]]
- [[_COMMUNITY_Auth Page Shell (base_auth.html)|Auth Page Shell (base_auth.html)]]
- [[_COMMUNITY_GeminiPromptTooLarge|GeminiPromptTooLarge]]
- [[_COMMUNITY_context_processors.py|context_processors.py]]
- [[_COMMUNITY_User|User]]
- [[_COMMUNITY_utils.ts|utils.ts]]
- [[_COMMUNITY_Icon 192x192|Icon 192x192]]
- [[_COMMUNITY_pay_fee()|pay_fee()]]
- [[_COMMUNITY_Performance Trend Chart|Performance Trend Chart]]
- [[_COMMUNITY_FastAPI Student Model (Legacy)|FastAPI Student Model (Legacy)]]
- [[_COMMUNITY_check_teacher_onboarding()|check_teacher_onboarding()]]
- [[_COMMUNITY_join_class()|join_class()]]
- [[_COMMUNITY_PostgreSQL Production Database|PostgreSQL Production Database]]
- [[_COMMUNITY_Student Empty State - Fantasy Quest Map|Student Empty State - Fantasy Quest Map]]
- [[_COMMUNITY_test_routes.py|test_routes.py]]
- [[_COMMUNITY_get_or_create_teacher_code()|get_or_create_teacher_code()]]
- [[_COMMUNITY_StudyResource|StudyResource]]
- [[_COMMUNITY_Playwright E2E Testing|Playwright E2E Testing]]
- [[_COMMUNITY_OTP-Based Authentication|OTP-Based Authentication]]
- [[_COMMUNITY_QuizAttempt|QuizAttempt]]
- [[_COMMUNITY_Accept base64 image of an answer sheet, return detected section scores.|Accept base64 image of an answer sheet, return detected section scores.]]
- [[_COMMUNITY_Save attendance with topic and portion notes.|Save attendance with topic and portion notes.]]
- [[_COMMUNITY_TestRecord|TestRecord]]
- [[_COMMUNITY_get_batch_workspace()|get_batch_workspace()]]
- [[_COMMUNITY_Quiz|Quiz]]
- [[_COMMUNITY_generate_dues()|generate_dues()]]
- [[_COMMUNITY_SupportTicket|SupportTicket]]
- [[_COMMUNITY_add_student()|add_student()]]
- [[_COMMUNITY_toggle_syllabus_topic()|toggle_syllabus_topic()]]
- [[_COMMUNITY_Returns a JSON list of students associated with the current teacher.     Used by|Returns a JSON list of students associated with the current teacher.     Used by]]
- [[_COMMUNITY_Attendance|Attendance]]
- [[_COMMUNITY_create_session()|create_session()]]
- [[_COMMUNITY_Calculates the monthly bill for a teacher based on active students.|Calculates the monthly bill for a teacher based on active students.]]
- [[_COMMUNITY_schedule_upcoming()|schedule_upcoming()]]
- [[_COMMUNITY_Manual connection check — hits Gemini and reports DB + AI status.|Manual connection check — hits Gemini and reports DB + AI status.]]
- [[_COMMUNITY_create_exam()|create_exam()]]
- [[_COMMUNITY_Syllabus overview — redirects to My Classes where syllabus is managed per-batch.|Syllabus overview — redirects to My Classes where syllabus is managed per-batch.]]
- [[_COMMUNITY_submit_post()|submit_post()]]
- [[_COMMUNITY_Decorator gate any AI route behind ai_credits, consume `cost` credits per call.|Decorator: gate any AI route behind ai_credits, consume `cost` credits per call.]]
- [[_COMMUNITY_moderate_student_corner()|moderate_student_corner()]]
- [[_COMMUNITY_PWA Offline Support|PWA Offline Support]]
- [[_COMMUNITY_Flask Dependency Stack|Flask Dependency Stack]]
- [[_COMMUNITY_Student Fee Dues View|Student Fee Dues View]]
- [[_COMMUNITY_Schemathesis API Fuzz Testing|Schemathesis API Fuzz Testing]]
- [[_COMMUNITY__partialsai_assistant.html|_partials/ai_assistant.html]]
- [[_COMMUNITY_Hero Carousel - Teacher Using Tablet|Hero Carousel - Teacher Using Tablet]]
- [[_COMMUNITY_TutorTrack Logo v8|TutorTrack Logo v8]]
- [[_COMMUNITY_Gunicorn Worker Config|Gunicorn Worker Config]]
- [[_COMMUNITY_Development Backlog|Development Backlog]]
- [[_COMMUNITY_Admin Router (Legacy)|Admin Router (Legacy)]]
- [[_COMMUNITY_base_student.html|base_student.html]]
- [[_COMMUNITY_Flask-SQLAlchemy ORM|Flask-SQLAlchemy ORM]]
- [[_COMMUNITY_Three-Act Execution Rule|Three-Act Execution Rule]]
- [[_COMMUNITY__partialsloading.html|_partials/loading.html]]
- [[_COMMUNITY__partialsempty_state.html|_partials/empty_state.html]]
- [[_COMMUNITY_Hero Carousel - Parent and Child on Tablet|Hero Carousel - Parent and Child on Tablet]]
- [[_COMMUNITY_Hero Carousel - Student Studying on Tablet|Hero Carousel - Student Studying on Tablet]]

## God Nodes (most connected - your core abstractions)
1. `Service layer modules.` - 37 edges
2. `User` - 20 edges
3. `CourseClass` - 19 edges
4. `StudentProfile` - 18 edges
5. `Flask context processors — injected into every template render.` - 11 edges
6. `Student Role` - 11 edges
7. `Auto-complete onboarding when teacher hits all three milestones.` - 10 edges
8. `Attach all context processors to *app*.` - 10 edges
9. `TutorTrack AI Platform` - 10 edges
10. `Teacher Role` - 10 edges

## Surprising Connections (you probably didn't know these)
- `User Model` --conceptually_related_to--> `Settings Page (Profile + UPI + Delete)`  [INFERRED]
  app.py → templates/settings.html
- `Forgot Password / Token Reset Flow` --implements--> `Reset Password Form`  [EXTRACTED]
  app.py → templates/reset_password.html
- `gemini_generate()` --calls--> `test_gemini_helper_rejects_oversized_prompt()`  [INFERRED]
  /Users/lakshmi/Documents/GitHub/TutorTrack AI/app/services/ai_service.py → /Users/lakshmi/Documents/GitHub/TutorTrack AI/tests/test_gemini_cap.py
- `FastAPI Archive — Legacy Backend` --references--> `FastAPI Student Model (Legacy)`  [INFERRED]
  fastapi-archive/README.md → fastapi-archive/backend/models.py
- `TutorTrack AI Platform` --built_with--> `Flask Web Framework`  [EXTRACTED]
  Presentation.md → requirements.txt

## Hyperedges (group relationships)
- **AI Feature Stack** — features_ocr_grading, features_quiz_engine, features_parental_engagement, requirements_google_genai, models_gemini_fleet [INFERRED]
- **Three-Layer Testing Infrastructure** — testing_playwright, testing_argos_ci, testing_schemathesis_tool, testing_backdoor_bots [INFERRED]
- **Security Hardening Response** — security_audit, security_critical_payment, security_critical_admin_signup, security_critical_data_leak, constitution_rls_enforcement, requirements_flask_limiter, requirements_flask_talisman [INFERRED]
- **TutorTrack AI Unified Design System** — stitch_student_portal_ui, stitch_parent_portal_paywall_ui, stitch_teacher_dashboard_ui, stitch_teacher_fee_ledger_verification_ui, stitch_class_management_ledger_ui, stitch_student_fee_payment_dashboard_ui, stitch_secure_authentication_ui [EXTRACTED 1.00]
- **Three User Role Personas (Student, Tutor, Parent)** — feature_card_student_photo, feature_card_tutor_photo, feature_card_parent_photo, empty_state_teacher_desk_3d, empty_state_student_quest_map, empty_state_parent_handholding [EXTRACTED 1.00]
- **Hero Carousel Landing Page Imagery** — hero_carousel_parent_child_tablet, hero_carousel_teacher_with_tablet, hero_carousel_student_studying [EXTRACTED 1.00]

## Communities

### Community 0 - "app.py"
Cohesion: 0.02
Nodes (16): Badge, CurriculumMaster, ExamSection, MasterSyllabus, MigrationLog, Plan, # TODO: Implement actual JWT token validation if using decoupled frontend, StudentBadge (+8 more)

### Community 1 - "Service layer modules."
Cohesion: 0.04
Nodes (70): app_extensions, Exam, ExamSection, Homework, HomeworkStatus, Quiz, QuizAttempt, TestRecord, TestScore, Exam, ExamSection, Score, Quiz, QuizAttempt, Homework, Ho (+62 more)

### Community 2 - "base.html"
Cohesion: 0.05
Nodes (44): AI Vision Grading, payment/checkout.html, Claim Student Profile Page, Course/Class Detail Page, _partials/create_class_modal.html, AI Platform Assistant, Attendance Feature, Fee Management Feature (+36 more)

### Community 3 - "ai_service.py"
Cohesion: 0.06
Nodes (34): gemini_generate(), _gemini_prompt_len(), GeminiPromptTooLarge, get_ai_service_config(), _guarded_generate_content(), Gemini AI client initialization, prompt guard, and helpers., Return ``(model_name, temperature)`` based on user tier., Raised when a caller exceeds GEMINI_PROMPT_MAX_CHARS. (+26 more)

### Community 4 - "helpers.py"
Cohesion: 0.08
Nodes (29): admin_required(), Reusable route decorators., Gate AI routes behind credit balance, consuming ``cost`` per call.      Supports, Restrict route to superadmin users., require_ai_credits(), flask, flask_login, flask_mail (+21 more)

### Community 5 - "Class Management Ledger"
Cohesion: 0.09
Nodes (41): Class Management Ledger Screenshot, Class Management Ledger, Material Design 3 with Tailwind CSS, Class, Fee / Payment, Parent, Performance Data, Student (+33 more)

### Community 6 - "TutorTrack AI Platform"
Cohesion: 0.06
Nodes (36): Pro Plan, PSPM Monetization Model, Student Count Engine, Supabase Storage Bucket, Supabase RLS Enforcement, Smart Attendance Engine, Batch Workspace (Syllabus GPS), Dynamic Class Analytics (+28 more)

### Community 7 - "test_auth_routes.py"
Cohesion: 0.07
Nodes (8): pytest, Auth-route smoke + regression tests.  Covers fixes from the security audit:   S1, S12: Gemini prompt length cap., test_gemini_helper_rejects_oversized_prompt(), Payment-related route protection tests (S2, S3, S5).  These routes were original, Schemathesis property-based fuzz tests for /api/* and friends.  What this catche, One property-based test per (method, path) combination.      Schemathesis genera, test_api_contract()

### Community 8 - "test"
Cohesion: 0.1
Nodes (6): app, dotenv, playwright, test, users_lakshmi_documents_github_tutortrack_ai_tests_bots_utils, TutorTrack AI - Application Entry Point  This file serves as the facade for the

### Community 9 - "TutorTrackOrchestrator"
Cohesion: 0.14
Nodes (9): app(), Shared pytest fixtures.  Hits the real Flask app with a SQLite in-memory databas, Yields the Flask app with CSRF disabled and a clean SQLite DB., json, Trigger the DesignBot using the last URL from shared state., TutorTrackOrchestrator, subprocess, sys (+1 more)

### Community 10 - "User Model"
Cohesion: 0.11
Nodes (20): Admin Dashboard — User Approval & Management, Gemini AI Student Insights, OTP Email Auth Flow, CourseClass Model, Auto-Migration on Startup, Enrollment Model, Fee Ledger — Due Generation & UPI Tracking, FeeLedger Model (+12 more)

### Community 11 - "admin_dashboard.html"
Cohesion: 0.13
Nodes (19): Admin Dashboard Tab Bar, Approvals Tab, Financials Tab, Student List, Support Inbox Tab, Teacher List, User Management Section, Approve Teacher Form (+11 more)

### Community 12 - "api_create_batch()"
Cohesion: 0.18
Nodes (14): add_topic(), api_create_batch(), Batch, ClassSchedule, CourseClass, create_batch(), create_course(), DashboardBatch (+6 more)

### Community 13 - "Student Portal UI Design"
Cohesion: 0.19
Nodes (13): Feature Card - Parent Photo, Feature Card - Student Photo, Feature Card - Tutor Photo, Jane Doe Performance Trend Report Chart, Parent Engagement Premium Illustration, Class Management Ledger UI Design, Parent Portal Paywall UI Design, Secure Authentication UI Design (+5 more)

### Community 14 - "StudentProfile"
Cohesion: 0.21
Nodes (11): add_student_to_batch(), api_create_homework(), assign_roster_student(), create_homework(), _generate_family_code(), Homework, homework_and_assignments(), HomeworkStatus (+3 more)

### Community 15 - "get_ai_service_config()"
Cohesion: 0.2
Nodes (10): ai_insight(), api_remind_fee(), dispatch_monthly_reports(), get_ai_service_config(), parent_dashboard(), Return (model_name, temperature) based on user tier., API version of remind_fee for AJAX calls if needed., Sends a professional email using a Jinja2 template. (+2 more)

### Community 16 - "Auth Page Shell (base_auth.html)"
Cohesion: 0.33
Nodes (9): Forgot Password / Token Reset Flow, send_reset_email(), URLSafeTimedSerializer Token Engine, Auth Page Shell (base_auth.html), Forgot Password Form, Login Form, Reset Password Form, Signup Form (+1 more)

### Community 17 - "GeminiPromptTooLarge"
Cohesion: 0.25
Nodes (8): gemini_generate(), _gemini_prompt_len(), GeminiPromptTooLarge, _guarded_generate_content(), Best-effort character count for a Gemini `contents` argument.      google-genai, S12 FIX: single chokepoint for Gemini calls. Enforces the prompt     length cap, Raised when a caller exceeds GEMINI_PROMPT_MAX_CHARS., ValueError

### Community 18 - "context_processors.py"
Cohesion: 0.43
Nodes (6): check_teacher_onboarding(), inject_globals(), inject_pending_approvals(), inject_teacher_courses(), inject_teacher_notifications(), register_context_processors()

### Community 19 - "User"
Cohesion: 0.29
Nodes (7): _generate_student_code(), Test-only backdoor: upserts a superadmin and calls login_user()., testing_login_as_admin(), testing_login_as_parent(), testing_login_as_student(), User, UserMixin

### Community 20 - "utils.ts"
Cohesion: 0.47
Nodes (5): fs, path, getSharedState(), readSharedState(), updateSharedState()

### Community 21 - "Icon 192x192"
Cohesion: 0.6
Nodes (6): Icon 192x192, Icon 512x512, Graduation Cap Icon, Connected Network Nodes, Growth Arrow, Brand Identity System

### Community 22 - "pay_fee()"
Cohesion: 0.4
Nodes (5): generate_qr_url(), generate_upi_link(), pay_fee(), Generates a standard UPI payment link., Generates a QR code URL using the QRServer API.

### Community 23 - "Performance Trend Chart"
Cohesion: 0.5
Nodes (5): Assessment 2026-02-04, Assessment 2026-02-20, Performance Trend Chart, Jane Doe, Student Performance Reporting

### Community 24 - "FastAPI Student Model (Legacy)"
Cohesion: 0.4
Nodes (5): FastAPI Archive — Legacy Backend, FastAPI JWT Auth (Legacy), Grade Service — Performance Calc (Legacy), FastAPI Student Model (Legacy), Records Router — CRUD (Legacy)

### Community 25 - "check_teacher_onboarding()"
Cohesion: 0.5
Nodes (4): check_teacher_onboarding(), grade_exam(), Auto-complete onboarding when teacher hits all three milestones., Score

### Community 26 - "join_class()"
Cohesion: 0.5
Nodes (4): Enrollment, join_class(), student_join(), StudentRoster

### Community 27 - "PostgreSQL Production Database"
Cohesion: 0.5
Nodes (4): Render PostgreSQL Backups, PostgreSQL Production Database, SQLite Development Database, Render Deployment

### Community 28 - "Student Empty State - Fantasy Quest Map"
Cohesion: 0.5
Nodes (4): Parent Empty State - 3D Hands Holding Illustration, Student Empty State - Fantasy Quest Map, Teacher Empty State - 3D Desk Illustration, Quest Map Minimal Learning Path Diagram

### Community 29 - "test_routes.py"
Cohesion: 0.67
Nodes (2): requests, warnings

### Community 30 - "get_or_create_teacher_code()"
Cohesion: 0.67
Nodes (3): dashboard(), get_or_create_teacher_code(), TeacherCode

### Community 31 - "StudyResource"
Cohesion: 0.67
Nodes (3): Foundation for NotebookLM-style Study Studio (RAG)., StudyResource, upload_resource()

### Community 32 - "Playwright E2E Testing"
Cohesion: 0.67
Nodes (3): Argos-CI Visual Regression, Backdoor Testing Bots, Playwright E2E Testing

### Community 33 - "OTP-Based Authentication"
Cohesion: 0.67
Nodes (3): OTP-Based Authentication, Flask-Mail, Twilio SMS SDK

### Community 34 - "QuizAttempt"
Cohesion: 1.0
Nodes (2): QuizAttempt, submit_quiz()

### Community 35 - "Accept base64 image of an answer sheet, return detected section scores."
Cohesion: 1.0
Nodes (2): Accept base64 image of an answer sheet, return detected section scores., vision_grade()

### Community 36 - "Save attendance with topic and portion notes."
Cohesion: 1.0
Nodes (2): Save attendance with topic and portion notes., save_attendance()

### Community 37 - "TestRecord"
Cohesion: 1.0
Nodes (2): add_marks(), TestRecord

### Community 38 - "get_batch_workspace()"
Cohesion: 1.0
Nodes (2): get_batch_workspace(), Fetches the batch details, the roster of enrolled students,      and the NCERT s

### Community 39 - "Quiz"
Cohesion: 1.0
Nodes (2): generate_ai_quiz(), Quiz

### Community 40 - "generate_dues()"
Cohesion: 1.0
Nodes (2): FeeLedger, generate_dues()

### Community 41 - "SupportTicket"
Cohesion: 1.0
Nodes (2): submit_ticket(), SupportTicket

### Community 42 - "add_student()"
Cohesion: 1.0
Nodes (2): add_student(), Student

### Community 43 - "toggle_syllabus_topic()"
Cohesion: 1.0
Nodes (2): Toggles the completed status of a syllabus topic for a specific batch., toggle_syllabus_topic()

### Community 44 - "Returns a JSON list of students associated with the current teacher.     Used by"
Cohesion: 1.0
Nodes (2): api_students(), Returns a JSON list of students associated with the current teacher.     Used by

### Community 45 - "Attendance"
Cohesion: 1.0
Nodes (2): Attendance, take_attendance()

### Community 46 - "create_session()"
Cohesion: 1.0
Nodes (2): ClassSession, create_session()

### Community 47 - "Calculates the monthly bill for a teacher based on active students."
Cohesion: 1.0
Nodes (2): calculate_teacher_bill(), Calculates the monthly bill for a teacher based on active students.

### Community 48 - "schedule_upcoming()"
Cohesion: 1.0
Nodes (2): schedule_upcoming(), to_ist()

### Community 49 - "Manual connection check — hits Gemini and reports DB + AI status."
Cohesion: 1.0
Nodes (2): ai_health(), Manual connection check — hits Gemini and reports DB + AI status.

### Community 50 - "create_exam()"
Cohesion: 1.0
Nodes (2): create_exam(), Exam

### Community 51 - "Syllabus overview — redirects to My Classes where syllabus is managed per-batch."
Cohesion: 1.0
Nodes (2): Syllabus overview — redirects to My Classes where syllabus is managed per-batch., teacher_syllabus()

### Community 52 - "submit_post()"
Cohesion: 1.0
Nodes (2): StudentPost, submit_post()

### Community 53 - "Decorator: gate any AI route behind ai_credits, consume `cost` credits per call."
Cohesion: 1.0
Nodes (2): Decorator: gate any AI route behind ai_credits, consume `cost` credits per call., require_ai_credits()

### Community 54 - "moderate_student_corner()"
Cohesion: 1.0
Nodes (2): moderate_student_corner(), Student post moderation queue — redirects to dashboard where posts are managed.

### Community 55 - "PWA Offline Support"
Cohesion: 1.0
Nodes (2): Service Worker Cache Strategy, PWA Offline Support

### Community 56 - "Flask Dependency Stack"
Cohesion: 1.0
Nodes (2): TutorTrack AI Project Overview, Flask Dependency Stack

### Community 57 - "Student Fee Dues View"
Cohesion: 1.0
Nodes (2): Student Fee Dues View, Student Portal Home

### Community 58 - "Schemathesis API Fuzz Testing"
Cohesion: 1.0
Nodes (2): Schemathesis API Fuzzer, Schemathesis API Fuzz Testing

### Community 59 - "_partials/ai_assistant.html"
Cohesion: 1.0
Nodes (2): _partials/ai_assistant.html, Gemini Pro AI Backend

### Community 60 - "Hero Carousel - Teacher Using Tablet"
Cohesion: 1.0
Nodes (2): Hero Carousel - Teacher Using Tablet, Hero Education Classroom Photo

### Community 61 - "TutorTrack Logo v8"
Cohesion: 1.0
Nodes (2): TutorTrack Logo v7, TutorTrack Logo v8

### Community 64 - "Gunicorn Worker Config"
Cohesion: 1.0
Nodes (1): Gunicorn Worker Config

### Community 65 - "Development Backlog"
Cohesion: 1.0
Nodes (1): Development Backlog

### Community 66 - "Admin Router (Legacy)"
Cohesion: 1.0
Nodes (1): Admin Router (Legacy)

### Community 67 - "base_student.html"
Cohesion: 1.0
Nodes (1): base_student.html

### Community 68 - "Flask-SQLAlchemy ORM"
Cohesion: 1.0
Nodes (1): Flask-SQLAlchemy ORM

### Community 69 - "Three-Act Execution Rule"
Cohesion: 1.0
Nodes (1): Three-Act Execution Rule

### Community 70 - "_partials/loading.html"
Cohesion: 1.0
Nodes (1): _partials/loading.html

### Community 71 - "_partials/empty_state.html"
Cohesion: 1.0
Nodes (1): _partials/empty_state.html

### Community 72 - "Hero Carousel - Parent and Child on Tablet"
Cohesion: 1.0
Nodes (1): Hero Carousel - Parent and Child on Tablet

### Community 73 - "Hero Carousel - Student Studying on Tablet"
Cohesion: 1.0
Nodes (1): Hero Carousel - Student Studying on Tablet

## Knowledge Gaps
- **143 isolated node(s):** `Trigger the DesignBot using the last URL from shared state.`, `Gunicorn config.  `preload_app=True` (O4 fix): the WSGI module is imported ONCE`, `MasterSyllabus`, `MigrationLog`, `ExamSection` (+138 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **Thin community `test_routes.py`** (3 nodes): `requests`, `test_routes.py`, `warnings`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `QuizAttempt`** (2 nodes): `QuizAttempt`, `submit_quiz()`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Accept base64 image of an answer sheet, return detected section scores.`** (2 nodes): `Accept base64 image of an answer sheet, return detected section scores.`, `vision_grade()`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Save attendance with topic and portion notes.`** (2 nodes): `Save attendance with topic and portion notes.`, `save_attendance()`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `TestRecord`** (2 nodes): `add_marks()`, `TestRecord`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `get_batch_workspace()`** (2 nodes): `get_batch_workspace()`, `Fetches the batch details, the roster of enrolled students,      and the NCERT s`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Quiz`** (2 nodes): `generate_ai_quiz()`, `Quiz`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `generate_dues()`** (2 nodes): `FeeLedger`, `generate_dues()`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `SupportTicket`** (2 nodes): `submit_ticket()`, `SupportTicket`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `add_student()`** (2 nodes): `add_student()`, `Student`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `toggle_syllabus_topic()`** (2 nodes): `Toggles the completed status of a syllabus topic for a specific batch.`, `toggle_syllabus_topic()`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Returns a JSON list of students associated with the current teacher.     Used by`** (2 nodes): `api_students()`, `Returns a JSON list of students associated with the current teacher.     Used by`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Attendance`** (2 nodes): `Attendance`, `take_attendance()`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `create_session()`** (2 nodes): `ClassSession`, `create_session()`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Calculates the monthly bill for a teacher based on active students.`** (2 nodes): `calculate_teacher_bill()`, `Calculates the monthly bill for a teacher based on active students.`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `schedule_upcoming()`** (2 nodes): `schedule_upcoming()`, `to_ist()`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Manual connection check — hits Gemini and reports DB + AI status.`** (2 nodes): `ai_health()`, `Manual connection check — hits Gemini and reports DB + AI status.`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `create_exam()`** (2 nodes): `create_exam()`, `Exam`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Syllabus overview — redirects to My Classes where syllabus is managed per-batch.`** (2 nodes): `Syllabus overview — redirects to My Classes where syllabus is managed per-batch.`, `teacher_syllabus()`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `submit_post()`** (2 nodes): `StudentPost`, `submit_post()`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Decorator: gate any AI route behind ai_credits, consume `cost` credits per call.`** (2 nodes): `Decorator: gate any AI route behind ai_credits, consume `cost` credits per call.`, `require_ai_credits()`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `moderate_student_corner()`** (2 nodes): `moderate_student_corner()`, `Student post moderation queue — redirects to dashboard where posts are managed.`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `PWA Offline Support`** (2 nodes): `Service Worker Cache Strategy`, `PWA Offline Support`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Flask Dependency Stack`** (2 nodes): `TutorTrack AI Project Overview`, `Flask Dependency Stack`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Student Fee Dues View`** (2 nodes): `Student Fee Dues View`, `Student Portal Home`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Schemathesis API Fuzz Testing`** (2 nodes): `Schemathesis API Fuzzer`, `Schemathesis API Fuzz Testing`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `_partials/ai_assistant.html`** (2 nodes): `_partials/ai_assistant.html`, `Gemini Pro AI Backend`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Hero Carousel - Teacher Using Tablet`** (2 nodes): `Hero Carousel - Teacher Using Tablet`, `Hero Education Classroom Photo`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `TutorTrack Logo v8`** (2 nodes): `TutorTrack Logo v7`, `TutorTrack Logo v8`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Gunicorn Worker Config`** (1 nodes): `Gunicorn Worker Config`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Development Backlog`** (1 nodes): `Development Backlog`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Admin Router (Legacy)`** (1 nodes): `Admin Router (Legacy)`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `base_student.html`** (1 nodes): `base_student.html`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Flask-SQLAlchemy ORM`** (1 nodes): `Flask-SQLAlchemy ORM`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Three-Act Execution Rule`** (1 nodes): `Three-Act Execution Rule`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `_partials/loading.html`** (1 nodes): `_partials/loading.html`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `_partials/empty_state.html`** (1 nodes): `_partials/empty_state.html`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Hero Carousel - Parent and Child on Tablet`** (1 nodes): `Hero Carousel - Parent and Child on Tablet`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Hero Carousel - Student Studying on Tablet`** (1 nodes): `Hero Carousel - Student Studying on Tablet`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `send_reset_email()` connect `Auth Page Shell (base_auth.html)` to `app.py`?**
  _High betweenness centrality (0.014) - this node is a cross-community bridge._
- **Are the 33 inferred relationships involving `Service layer modules.` (e.g. with `TestRecord` and `TestScore`) actually correct?**
  _`Service layer modules.` has 33 INFERRED edges - model-reasoned connections that need verification._
- **Are the 18 inferred relationships involving `User` (e.g. with `seed_dashboard_data()` and `Flask context processors — injected into every template render.`) actually correct?**
  _`User` has 18 INFERRED edges - model-reasoned connections that need verification._
- **Are the 18 inferred relationships involving `CourseClass` (e.g. with `seed_dashboard_data()` and `Flask context processors — injected into every template render.`) actually correct?**
  _`CourseClass` has 18 INFERRED edges - model-reasoned connections that need verification._
- **What connects `Trigger the DesignBot using the last URL from shared state.`, `Gunicorn config.  `preload_app=True` (O4 fix): the WSGI module is imported ONCE`, `MasterSyllabus` to the rest of the system?**
  _143 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `app.py` be split into smaller, more focused modules?**
  _Cohesion score 0.02 - nodes in this community are weakly interconnected._
- **Should `Service layer modules.` be split into smaller, more focused modules?**
  _Cohesion score 0.04 - nodes in this community are weakly interconnected._