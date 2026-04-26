# TutorTrack AI Template Refactoring TODO

## Phase 1: Base Layouts
- [x] Create `templates/base.html` (Dashboard master layout)
- [x] Create `templates/base_auth.html` (Auth/landing master layout)

## Phase 2: Dashboard Child Pages (extend base.html)
- [x] Refactor `templates/index.html`
- [x] Refactor `templates/settings.html`
- [x] Refactor `templates/teacher_ledger.html`
- [x] Refactor `templates/student_fees.html`
- [x] Refactor `templates/course.html`
- [x] Refactor `templates/admin_dashboard.html`

## Phase 3: Auth Child Pages (extend base_auth.html)
- [x] Refactor `templates/login.html`
- [x] Refactor `templates/signup.html`
- [x] Refactor `templates/verify.html`

## Phase 4: Verification
- [x] Run Flask app and test all routes render without Jinja2 errors
- [x] Verify all static assets load correctly (CSS, manifest, icons, sw.js)

