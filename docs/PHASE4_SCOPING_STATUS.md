# Institute Phase 4 — Route Scoping Status (2026-06-11)

Phase 4 of the multi-tenancy plan (CLAUDE.md) is largely complete; this
documents what is done, what intentionally stays per-teacher, and what is
left.

## Done — using DataScopingService (institute OR solo fallback)

- blueprints/teacher_api.py (incl. monthly report dispatch via
  services/report_dispatch.py)
- blueprints/teacher/classes.py, students.py, assessments.py, batches.py,
  dashboard.py, communications.py

DataScopingService (app/services/data_scoping_service.py) provides:
scope_courses / scope_batches / scope_students / scope_finance /
scope_attendance / scope_exams / scope_scores / scope_homeworks and
has_resource_access(user, model, id).

## Intentionally per-teacher (NOT institute-shared) — confirmed by design

- blueprints/teacher_content/ai_tools.py — AI question sets and quizzes are
  authored content owned by the generating teacher (4 teacher_id filters).
  Sharing within an institute would be a feature decision, not scoping debt.
- blueprints/teacher_content/homework.py parent lookups (parent_id filters)
  — parent-scoped, correct as is.

## Remaining (small)

- blueprints/teacher_content/workspace.py — 1 owner-only filter; convert to
  scope_* when institute content sharing is decided.
- blueprints/teacher_content/exams.py draft route — uses direct
  course.user_id check; equivalent to has_resource_access, fine to migrate
  opportunistically.
- Cross-institute 403 test suite (Phase 5) not yet written — highest-value
  next step: a parametrized test that creates two institutes and asserts
  403/404 on every scoped route.

## Rule going forward

New teacher-facing queries MUST go through DataScopingService. Direct
`filter_by(teacher_id=current_user.id)` is only acceptable for authored
content explicitly decided to be private to the author.
