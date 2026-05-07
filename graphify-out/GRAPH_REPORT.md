# Graph Report - /Users/lakshmi/Documents/GitHub/TutorTrack AI  (2026-05-07)

## Corpus Check
- 52 files · ~100,432 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 302 nodes · 485 edges · 21 communities detected
- Extraction: 57% EXTRACTED · 21% INFERRED · 0% AMBIGUOUS · INFERRED: 100 edges (avg confidence: 0.61)
- Recent Infrastructure Shift: Migrated from legacy Tailwind CDN to Tailwind CSS v4 (Vite-powered).
- Recent UI Polish: Implemented 100px global content offset and 50% logo scaling for premium aesthetics.
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- [[_COMMUNITY_add_marks()  add_student()  add_topic()|add_marks() / add_student() / add_topic()]]
- [[_COMMUNITY_BaseModel  create_record()  delete_record()|BaseModel / create_record() / delete_record()]]
- [[_COMMUNITY_Class Management Ledger Screenshot  Class Management Ledger  Material Design 3 with Tailwind CSS|Class Management Ledger Screenshot / Class Management Ledger / Material Design 3 with Tailwind CSS]]
- [[_COMMUNITY_apiFetch()  clearErrors()  closeModal()|apiFetch() / clearErrors() / closeModal()]]
- [[_COMMUNITY_Admin Dashboard — User Approval & Management  Gemini AI Student Insights  OTP Email Auth Flow|Admin Dashboard — User Approval & Management / Gemini AI Student Insights / OTP Email Auth Flow]]
- [[_COMMUNITY_verify()  authenticate_admin()  change_admin_password()|verify() / authenticate_admin() / change_admin_password()]]
- [[_COMMUNITY_Admin Dashboard Tab Bar  Approvals Tab  Financials Tab|Admin Dashboard Tab Bar / Approvals Tab / Financials Tab]]
- [[_COMMUNITY_change_password()  login()  routersadmin.py — Authentication endpoints. Identical structure to the Guesthou|change_password() / login() / routers/admin.py — Authentication endpoints. Identical structure to the Guesthou]]
- [[_COMMUNITY_BaseSettings  Config  get_settings()|BaseSettings / Config / get_settings()]]
- [[_COMMUNITY_forgot_password()  Forgot Password  Token Reset Flow  send_reset_email()|forgot_password() / Forgot Password / Token Reset Flow / send_reset_email()]]
- [[_COMMUNITY_fmt_date()  now_ist()  servicesdate_utils.py — Shared datetime formatting helpers. Identical to the G|fmt_date() / now_ist() / services/date_utils.py — Shared date/time formatting helpers. Identical to the G]]
- [[_COMMUNITY_Icon 192x192  Icon 512x512  Graduation Cap Icon|Icon 192x192 / Icon 512x512 / Graduation Cap Icon]]
- [[_COMMUNITY_Assessment 2026-02-04  Assessment 2026-02-20  Performance Trend Chart|Assessment 2026-02-04 / Assessment 2026-02-20 / Performance Trend Chart]]
- [[_COMMUNITY_FastAPI Archive — Legacy Backend  FastAPI JWT Auth (Legacy)  Grade Service — Performance Calc (Legacy)|FastAPI Archive — Legacy Backend / FastAPI JWT Auth (Legacy) / Grade Service — Performance Calc (Legacy)]]
- [[_COMMUNITY_Service Worker Cache Strategy  PWA Offline Support|Service Worker Cache Strategy / PWA Offline Support]]
- [[_COMMUNITY_TutorTrack AI Project Overview  Flask Dependency Stack|TutorTrack AI Project Overview / Flask Dependency Stack]]
- [[_COMMUNITY_Student Fee Dues View  Student Portal Home|Student Fee Dues View / Student Portal Home]]
- [[_COMMUNITY_Gunicorn Worker Config|Gunicorn Worker Config]]
- [[_COMMUNITY_Development Backlog|Development Backlog]]
- [[_COMMUNITY_Admin Router (Legacy)|Admin Router (Legacy)]]
- [[_COMMUNITY_base_student.html|base_student.html]]

## God Nodes (most connected - your core abstractions)
1. `MessageResponse` - 15 edges
2. `Grade` - 14 edges
3. `RecordStatus` - 10 edges
4. `StudentRecordResponse` - 10 edges
5. `ClassAnalytics` - 10 edges
6. `StudentRecordCreate` - 9 edges
7. `StatusUpdate` - 9 edges
8. `get_db()` - 9 edges
9. `User Model` - 9 edges
10. `handleFormSubmit()` - 8 edges

## Surprising Connections (you probably didn't know these)
- `Settings Page (Profile + UPI + Delete)` --conceptually_related_to--> `User Model`  [INFERRED]
  templates/settings.html → app.py
- `Reset Password Form` --implements--> `Forgot Password / Token Reset Flow`  [EXTRACTED]
  templates/reset_password.html → app.py
- `FastAPI Archive — Legacy Backend` --references--> `FastAPI Student Model (Legacy)`  [INFERRED]
  fastapi-archive/README.md → fastapi-archive/backend/models.py
- `Forgot Password / Token Reset Flow` --calls--> `send_reset_email()`  [EXTRACTED]
  app.py → /Users/lakshmi/Documents/GitHub/TutorTrack AI/app.py
- `send_reset_email()` --calls--> `URLSafeTimedSerializer Token Engine`  [EXTRACTED]
  /Users/lakshmi/Documents/GitHub/TutorTrack AI/app.py → app.py

## Hyperedges (group relationships)
- **Complete branding icon system** — asset_icon_192, asset_icon_512, brand_graduation_cap, brand_network_nodes, brand_upward_arrow [1.0]
- **Student performance tracking workflow** — report_performance_trend, student_jane_doe, data_point_feb_04, data_point_feb_20, system_reporting [0.95]
- **Core platform identity and functions** — system_branding, system_reporting, asset_icon_192, asset_icon_512 [0.9]
- **Core Data Models** — app_user_model, app_courseclass_model, app_student_model, app_testrecord_model, app_feeledger_model [EXTRACTED]
- **Authentication Subsystem** — app_auth_flow, app_forgot_password_flow, app_send_reset_email, app_ts_serializer [EXTRACTED]
- **Authentication UI Flow** — login_form, signup_form, verify_otp_form, forgot_password_form, reset_password_form [EXTRACTED]
- **admin_user_mgmt_flow** — component_teacher_list, component_student_list, form_update_role, form_suspend_user, form_delete_user [INFERRED]
- **admin_approval_flow** — component_approvals_tab, form_approve_teacher [INFERRED]
- **admin_dashboard_tabs** — component_admin_tab_bar, component_user_management_section, component_approvals_tab, component_financials_tab, component_support_tab, javascript_showtab_function [INFERRED]
- **User Authentication Ecosystem** — secure_authentication_template, ui_component_role_toggle, entity_teacher, entity_student, entity_parent, flow_authentication_role_selection [1.0]
- **Teacher Operational Dashboard** — teacher_dashboard_template, teacher_fee_ledger_verification_template, class_management_ledger_template, ui_component_sidebar_navigation, ui_component_metric_cards, entity_teacher, entity_class, entity_fee_payment [1.0]
- **Student Engagement System** — student_portal_screenshot, student_fee_payment_dashboard_template, entity_student, entity_class, entity_performance_data, entity_fee_payment, flow_student_fee_payment, metric_learning_streak [0.9]
- **Parent Monitoring System** — parent_portal_paywall_template, entity_parent, entity_student, entity_performance_data, entity_fee_payment, ui_component_qr_code_payment, flow_parent_portal_access [0.9]
- **Financial Management System** — teacher_fee_ledger_verification_template, student_fee_payment_dashboard_template, parent_portal_paywall_template, entity_fee_payment, entity_teacher, entity_student, entity_parent, entity_verification_claim, ui_component_qr_code_payment, metric_unpaid_dues, metric_collection_rate [1.0]
- **Academic Progress Tracking** — class_management_ledger_template, student_portal_screenshot, performance_report_jane_doe, entity_class, entity_syllabus, entity_performance_data, ui_component_syllabus_checklist, metric_syllabus_mastery, metric_learning_streak [1.0]
- **Student Admission Workflow** — class_management_ledger_template, entity_teacher, entity_student, entity_student_admission, ui_component_waiting_room_list [0.9]
- **UPI Payment Integration** — student_fee_payment_dashboard_template, parent_portal_paywall_template, ui_component_qr_code_payment, entity_fee_payment, flow_student_fee_payment [1.0]
- **Material Design 3 Implementation** — design_system_material_design_3, secure_authentication_template, teacher_dashboard_template, teacher_fee_ledger_verification_template, class_management_ledger_template, student_fee_payment_dashboard_template, parent_portal_paywall_template, teacher_dashboard_screenshot, teacher_fee_ledger_screenshot, class_management_ledger_screenshot, student_fee_payment_screenshot [1.0]
- **Role-Based Access Control (RBAC)** — entity_teacher, entity_student, entity_parent, teacher_dashboard_template, student_portal_screenshot, parent_portal_paywall_template, flow_authentication_role_selection, ui_component_role_toggle [1.0]

## Communities

### Community 0 - "add_marks() / add_student() / add_topic()"
Cohesion: 1.2040816326530612
Nodes (21): add_marks(), add_student(), add_topic(), ai_insight(), CourseClass, create_course(), Enrollment, FeeLedger (+13 more)

### Community 1 - "BaseModel / create_record() / delete_record()"
Cohesion: 2.5416666666666665
Nodes (45): BaseModel, create_record(), delete_record(), get_admin_password(), get_all_records(), get_db(), get_record_by_doc_id(), database.py — Firebase Admin SDK initialisation and Firestore helpers. Adapted f (+37 more)

### Community 2 - "Class Management Ledger Screenshot / Class Management Ledger / Material Design 3 with Tailwind CSS"
Cohesion: 1.7073170731707317
Nodes (41): Class Management Ledger Screenshot, Class Management Ledger, Material Design 3 with Tailwind CSS, Class, Fee / Payment, Parent, Performance Data, Student (+33 more)

### Community 3 - "apiFetch() / clearErrors() / closeModal()"
Cohesion: 2.111111111111111
Nodes (22): apiFetch(), clearErrors(), closeModal(), computeGrade(), createRecord(), deleteRecord(), fetchRecords(), getFilteredRecords() (+14 more)

### Community 4 - "Admin Dashboard — User Approval & Management / Gemini AI Student Insights / OTP Email Auth Flow"
Cohesion: 1.0
Nodes (20): Admin Dashboard — User Approval & Management, Gemini AI Student Insights, OTP Email Auth Flow, CourseClass Model, Auto-Migration on Startup, Enrollment Model, Fee Ledger — Due Generation & UPI Tracking, FeeLedger Model (+12 more)

### Community 5 - "verify() / authenticate_admin() / change_admin_password()"
Cohesion: 1.4210526315789473
Nodes (18): verify(), authenticate_admin(), change_admin_password(), create_access_token(), decode_token(), _hash_for_bcrypt(), hash_password(), is_plain_text() (+10 more)

### Community 6 - "Admin Dashboard Tab Bar / Approvals Tab / Financials Tab"
Cohesion: 1.2105263157894737
Nodes (19): Admin Dashboard Tab Bar, Approvals Tab, Financials Tab, Student List, Support Inbox Tab, Teacher List, User Management Section, Approve Teacher Form (+11 more)

### Community 7 - "change_password() / login() / routers/admin.py — Authentication endpoints. Identical structure to the Guesthou"
Cohesion: 1.4705882352941178
Nodes (10): change_password(), login(), routers/admin.py — Authentication endpoints. Identical structure to the Guesthou, Verify admin credentials and return a JWT bearer token.     The token expires af, Change the admin password. Requires a valid JWT., ChangePasswordRequest, Config, LoginRequest (+2 more)

### Community 8 - "BaseSettings / Config / get_settings()"
Cohesion: 1.0
Nodes (12): BaseSettings, Config, get_settings(), config.py — All application settings loaded from environment variables. Never ha, Cached settings singleton — import and call this everywhere., Settings, init_firebase(), Initialise Firebase Admin SDK. Called once at app startup. (+4 more)

### Community 9 - "forgot_password() / Forgot Password / Token Reset Flow / send_reset_email()"
Cohesion: 1.3
Nodes (10): forgot_password(), Forgot Password / Token Reset Flow, send_reset_email(), URLSafeTimedSerializer Token Engine, Auth Page Shell (base_auth.html), Forgot Password Form, Login Form, Reset Password Form (+2 more)

### Community 10 - "fmt_date() / now_ist() / services/date_utils.py — Shared date/time formatting helpers. Identical to the G"
Cohesion: 0.8333333333333334
Nodes (5): fmt_date(), now_ist(), services/date_utils.py — Shared date/time formatting helpers. Identical to the G, Format YYYY-MM-DD → '12 Jun 2025' (cross-platform)., Return current time formatted in IST (Asia/Kolkata).

### Community 11 - "Icon 192x192 / Icon 512x512 / Graduation Cap Icon"
Cohesion: 1.5
Nodes (6): Icon 192x192, Icon 512x512, Graduation Cap Icon, Connected Network Nodes, Growth Arrow, Brand Identity System

### Community 12 - "Assessment 2026-02-04 / Assessment 2026-02-20 / Performance Trend Chart"
Cohesion: 1.0
Nodes (5): Assessment 2026-02-04, Assessment 2026-02-20, Performance Trend Chart, Jane Doe, Student Performance Reporting

### Community 13 - "FastAPI Archive — Legacy Backend / FastAPI JWT Auth (Legacy) / Grade Service — Performance Calc (Legacy)"
Cohesion: 0.8
Nodes (5): FastAPI Archive — Legacy Backend, FastAPI JWT Auth (Legacy), Grade Service — Performance Calc (Legacy), FastAPI Student Model (Legacy), Records Router — CRUD (Legacy)

### Community 14 - "Service Worker Cache Strategy / PWA Offline Support"
Cohesion: 0.5
Nodes (2): Service Worker Cache Strategy, PWA Offline Support

### Community 15 - "TutorTrack AI Project Overview / Flask Dependency Stack"
Cohesion: 0.5
Nodes (2): TutorTrack AI Project Overview, Flask Dependency Stack

### Community 16 - "Student Fee Dues View / Student Portal Home"
Cohesion: 0.5
Nodes (2): Student Fee Dues View, Student Portal Home

### Community 22 - "Gunicorn Worker Config"
Cohesion: 0.0
Nodes (1): Gunicorn Worker Config

### Community 23 - "Development Backlog"
Cohesion: 0.0
Nodes (1): Development Backlog

### Community 24 - "Admin Router (Legacy)"
Cohesion: 0.0
Nodes (1): Admin Router (Legacy)

### Community 25 - "base_student.html"
Cohesion: 0.0
Nodes (1): base_student.html

## Knowledge Gaps
- **51 isolated node(s):** `MasterSyllabus`, `TruncatingBcrypt`, `auth.py — JWT token creation/verification and admin login logic. Identical secur`, `Pre-hash to avoid bcrypt 72-byte limit.`, `Returns (token_string, expires_in_seconds).` (+46 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **Thin community `Service Worker Cache Strategy / PWA Offline Support`** (2 nodes): `Service Worker Cache Strategy`, `PWA Offline Support`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `TutorTrack AI Project Overview / Flask Dependency Stack`** (2 nodes): `TutorTrack AI Project Overview`, `Flask Dependency Stack`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Student Fee Dues View / Student Portal Home`** (2 nodes): `Student Fee Dues View`, `Student Portal Home`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Gunicorn Worker Config`** (1 nodes): `Gunicorn Worker Config`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Development Backlog`** (1 nodes): `Development Backlog`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Admin Router (Legacy)`** (1 nodes): `Admin Router (Legacy)`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `base_student.html`** (1 nodes): `base_student.html`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `verify()` connect `verify() / authenticate_admin() / change_admin_password()` to `add_marks() / add_student() / add_topic()`?**
  _High betweenness centrality (0.059) - this node is a cross-community bridge._
- **Why does `authenticate_admin()` connect `verify() / authenticate_admin() / change_admin_password()` to `BaseModel / create_record() / delete_record()`, `change_password() / login() / routers/admin.py — Authentication endpoints. Identical structure to the Guesthou`?**
  _High betweenness centrality (0.056) - this node is a cross-community bridge._
- **Are the 13 inferred relationships involving `MessageResponse` (e.g. with `routers/records.py — All student-record-related endpoints.  Adapted from the Gue` and `Convert a raw Firestore dict to a validated StudentRecordResponse.`) actually correct?**
  _`MessageResponse` has 13 INFERRED edges - model-reasoned connections that need verification._
- **Are the 10 inferred relationships involving `Grade` (e.g. with `routers/records.py — All student-record-related endpoints.  Adapted from the Gue` and `Convert a raw Firestore dict to a validated StudentRecordResponse.`) actually correct?**
  _`Grade` has 10 INFERRED edges - model-reasoned connections that need verification._
- **Are the 7 inferred relationships involving `RecordStatus` (e.g. with `routers/records.py — All student-record-related endpoints.  Adapted from the Gue` and `Convert a raw Firestore dict to a validated StudentRecordResponse.`) actually correct?**
  _`RecordStatus` has 7 INFERRED edges - model-reasoned connections that need verification._
---

## 🛠️ Recent Architectural Shifts (Post-Graph)
_Developments made after the initial graph check on 2026-04-27:_

- **Tailwind CSS v4 Migration**: The project has fully transitioned from the legacy Play-CDN to a high-performance local production build using @tailwindcss/vite.
- **Infrastructure Cleanup**: Removed all https://cdn.tailwindcss.com dependencies from Flask templates and tightened Content Security Policy (CSP) in app.py.
- **Premium UX Refinement**: 
  - Reduced overall Navbar height by 40% and tightened interactive element spacing.
  - Increased Branding Logo visibility by **50%** across the entire platform.
  - Implemented a **100px global layout spacer** to ensure maximum content clearance and reduced visual clutter.
