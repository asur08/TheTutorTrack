# TutorTrack AI Guide & Context

## Development Commands

* **Start Flask Dev Server**: `python app.py` or `python wsgi.py` (ensure virtualenv is active: `source venv/bin/activate`)
* **Build Tailwind CSS**: `npm run build:css`
* **Watch Tailwind CSS**: `npm run watch:css`
* **Run Python Tests**: `pytest`
* **Run Playwright E2E Tests**: `npx playwright test`
* **Run visual Playwright E2E Tests**: `npm run test:visual`

---

## Coding Standards & Rules (from tutortrack_constitution.md)

### 1. Primary Directive
* **Stability over Speed**: Do not introduce new libraries, frameworks, or design patterns without explicit permission. Do not guess database schemas.

### 2. Execution Workflow
* **ACT 1 (Analyze)**: Read existing files and map dependencies.
* **ACT 2 (Architect)**: Write out a brief plan of action, identifying potential conflicts.
* **ACT 3 (Execute)**: Write clean, defensive code conforming to syntax rules.

### 3. Backend (Flask)
* **Error Handling**: NEVER allow 500 Internal Server Errors to surface as HTML pages. Wrap execution block-by-block or globally and return JSON: `{"error": "Message", "details": str(e)}` with appropriate HTTP status codes.
* **Timezones**: Database timestamps MUST be UTC (`datetime.utcnow()`). API responses and displays MUST convert to Indian Standard Time (IST) using the `format_ist_date()` helper.
* **Supabase Client**: Initialize once per route context and pass the user's Auth token in headers to ensure Row Level Security (RLS) policies trigger correctly.

### 4. Database (Supabase / Postgres)
* **Naming Conventions**: `snake_case` for all tables and columns.
* **Security**: Respect Row Level Security (RLS). Do not bypass RLS unless absolutely necessary for administrative/backend-only scripts.

---

## Active Implementation Plan: Institute Multi-Tenancy

### The Problem
TutorTrack today = **one teacher = one silo**. No way for an institute like Angle Tuition Center to onboard multiple teachers under one roof with centralized billing and admin oversight.
`User.institute_name` exists but is cosmetic — no relational data, no scoping, no shared quotas.

---

### Phase 1: Foundation — Schema (2-3 days)

**New tables:**

| Table | Purpose |
|-------|---------|
| **Institute** | name, address, logo_url, subscription_plan, razorpay_subscription_id, admin_user_id, is_active |
| **InstituteTeacher** | institute_id, user_id, role (coordinator/instructor), joined_at, is_active |
| **InstituteInvitation** | institute_id, email, token, expires_at, created_by |

**Modify existing tables** — add nullable `institute_id` FK to:
- CourseClass, Batch, StudentProfile, FeeLedger, Attendance, Exam, Score, Homework

**Extend User** — add `primary_institute_id` + `institute_admin_of` FKs (both nullable for backwards compat)

3 migrations: `0015_add_institutes`, `0016_add_institute_fks`, `0017_extend_user_model`

---

### Phase 2: Service Layer + Auth (2-3 days)

**New services:**
- **InstituteService** — CRUD, invite_teacher(), accept_invitation(), remove_teacher()
- **DataScopingService** — single source of truth for institute-scoped queries
- **QuotaService** — institute-level quota checks (replaces per-user checks for center/enterprise plans)
- **SubscriptionService** — Razorpay subscription at institute level

**New decorators:**
- `@institute_admin_required` — gates admin-only routes
- `@institute_scope_required` — verifies user belongs to same institute as resource

**Dual-role support:** Admin who teaches gets `role="teacher"` + `institute_admin_of=institute.id`. Auth checks both columns.

---

### Phase 3: Institute Blueprint (2-3 days)

New `blueprints/institute/` package:

| Route | Purpose |
|-------|---------|
| `/institute/dashboard` | KPIs: teacher count, student count, attendance %, fee collection |
| `/institute/teachers` | List, invite, remove teachers |
| `/institute/invite` | Send email invitations with token |
| `/institute/join/<token>` | Teacher accepts invitation |
| `/institute/settings` | Name, logo, address |
| `/institute/billing` | Plan, payment method, Razorpay subscription |
| `/institute/analytics` | Aggregated stats across all teachers |

---

### Phase 4: Scope Existing Routes (4-5 days) — **Highest Risk**

Modify every teacher blueprint query from:
```python
# Before
CourseClass.query.filter_by(user_id=current_user.id)

# After  
CourseClass.query.filter(
    db.or_(
        CourseClass.institute_id == current_user.primary_institute_id,
        db.and_(CourseClass.institute_id.is_(None), CourseClass.user_id == current_user.id)
    )
)
```

This OR logic preserves backwards compat — solo teachers (no institute) still work via user_id scoping.

Also extend: auth signup (institute creation flow), payment blueprint (institute billing).

---

### Phase 5: Testing (2-3 days)

| Test Type | Focus |
|-----------|-------|
| Unit | InstituteService, DataScopingService, QuotaService |
| Integration | Signup flow, invite/accept, billing webhook |
| **Backwards compat** | Solo teachers still work — **CRITICAL** |
| Security | Cross-institute access returns 403 |
| Performance | Dashboard with 500+ students < 2s |

---

### Phase 6: Data Migration (1-2 days, production)

Two scripts:
1. **migrate_existing_users.py** — create implicit Institute per solo teacher, set `primary_institute_id`
2. **backfill_institute_ids.py** — set `institute_id` on all existing CourseClass/Batch/Student rows

Must run in staging first, verify, then production during low-traffic window.

---

### Key Risks

| Risk | Severity | Mitigation |
|------|----------|------------|
| **Cross-institute data leak** | CRITICAL | DataScopingService as single source of truth + 403 tests on every route |
| **Backwards compat break** | CRITICAL | All new FKs nullable, OR-logic in queries, dedicated test suite |
| **Razorpay subscription failures** | HIGH | Idempotent creation, signature verification, daily reconciliation |
| **Role confusion (admin+teacher)** | MEDIUM | Separate columns, explicit badge in UI |

---

### Pricing Model for Institutes

Current tiers already hint at this:

| Tier | Target | Monthly |
|------|--------|---------|
| Starter | Solo tutor | Free/Low |
| Pro | Serious tutor | Mid |
| **Center** | **Small institute (1-8 teachers)** | Higher |
| **Enterprise** | **Large institute (unlimited)** | Custom |

Center and Enterprise become institute-level plans. Solo teachers stay on Starter/Pro with user-level billing.

---

### Angle Tuition Center Specifics

* **Structure**: 1 admin (owner/coordinator), 3-10 teachers (each running separate classes), 100-300 students (can belong to multiple classes/teachers).
* **Core Requirements**:
  * Centralized fee tracking dashboard for the administrator.
  * Shared parent portal across all children classes.
  * Consolidated timetable view of all teacher schedules.
