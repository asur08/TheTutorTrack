# Schema Drift Report (C4)

Generated: 2026-06-11. Method: built a fresh database purely from Alembic
migrations (`flask db upgrade` with `FLASK_SKIP_SCHEMA_GUARD=true`), then
diffed it against the SQLAlchemy model metadata.

## Schema-management mechanisms in play (three, conflicting)

1. **Alembic** — `migrations/versions/` (18 revisions through
   `0018_add_join_code_and_requests` / institute branch revisions).
   Run by Procfile (`flask db upgrade`) before gunicorn starts.
2. **`db.create_all()`** — only under `APP_ENV=testing` (app/__init__.py).
3. **Boot-time DDL guards** — seven `_ensure_*` functions in
   `app/__init__.py` (lines ~173–520), executed on every boot unless
   `FLASK_SKIP_SCHEMA_GUARD=true`:
   `_ensure_model_tables`, `_ensure_file_hash_columns`, `_ensure_plan_columns`,
   `_ensure_consent_columns`, `_ensure_profile_onboarding_columns`,
   `_ensure_student_access_token`, `_ensure_institute_and_missing_columns`.

Production currently boots correctly **only because of mechanism 3**.

## Drift inventory

### Tables defined in models but absent from migrations (created only by `_ensure_model_tables`)

ai_generated_sets, audit_logs, badges, consent_audit_logs,
generated_questions, institute_invitations, institute_join_requests,
institute_teachers, institutes, parent_interactions, plans, quiz_attempts,
quizzes, student_badges, study_resource_assignments, study_resources,
whatsapp_onboarding_states  (17 tables)

### Columns in models missing from migration-built schema (added only by runtime ALTERs)

| Table | Missing columns |
|---|---|
| attendance | institute_id |
| batches | dormant_allowance_used, dormant_until, institute_id, is_dormant |
| class_sessions | is_final_lesson, portion_notes, topic_id |
| course_classes | institute_id |
| exams | institute_id |
| fee_ledger | institute_id |
| homeworks | created_at, file_hash, institute_id, topic_name |
| scores | exam_section_id, institute_id |
| student_profiles | access_token, avatar_emoji, date_of_birth, has_deep_insight, institute_id, parent_phone |
| users | age, app_metadata_json, avatar_url, consent_granted, consent_timestamp, created_at, credits_reset_at, display_name, has_completed_profile_onboarding, institute_admin_of, linked_at, linked_batch_id, linked_teacher_id, parent_guardian_email, plan_type, primary_institute_id, student_code, trial_started_at, uuid |

### Columns in migration-built schema absent from models (reverse drift)

| Table | Extra columns in DB |
|---|---|
| batches | created_at, deleted_at, updated_at |
| course_classes | created_at, deleted_at, updated_at |
| exams | updated_at |
| fee_ledger | updated_at |
| homeworks | updated_at |
| student_profiles | deleted_at, updated_at |

These were added by early migrations and later dropped from the models —
or never modeled. They are harmless at runtime but block clean autogenerate.

## Migration strategy (do NOT remove guards before step 4)

1. **Snapshot reality.** In staging, run the app once (guards active), then
   `alembic revision --autogenerate -m "0019_reconcile_runtime_guards"`
   against that database. Audit the generated migration by hand against the
   table above — autogenerate will also try to drop the reverse-drift
   columns; decide each case explicitly (keep `*_at` columns and add them to
   models, or drop them in the migration).
2. **Make the reconciliation migration idempotent-safe** for databases that
   already have guard-created objects: wrap `op.create_table` /
   `op.add_column` with inspector existence checks (same pattern the guards
   use), since production already has everything.
3. **Verify**: fresh DB from migrations only (`FLASK_SKIP_SCHEMA_GUARD=true`)
   must produce zero diff vs model metadata (re-run the diff script from this
   report). Run full pytest suite against it.
4. **Only then** demote guards: first boot production with
   `FLASK_SKIP_SCHEMA_GUARD=true` for one release while keeping the code,
   then delete the `_ensure_*` functions in the following release.
5. **Add CI drift gate**: a test that builds the schema from migrations and
   asserts no diff against model metadata, so drift can never silently
   reaccumulate.

## Risk notes

- Runtime guards execute DDL on every boot of every deployment; combined
  with `preload_app=true` this previously also ran in the gunicorn master.
  Concurrent deploys can race DDL (Postgres locks make this slow, not
  corrupting, but it has caused boot stalls).
- Until step 3 passes, never run a fresh environment without the guards —
  it will be missing 17 tables.
