# Backup & Recovery — TutorTrack AI

Plain-English guide to what's backed up, how often, and how to restore.
Treat this as the operational contract; update it before changing the
hosting topology.

---

## What's stored where

| Surface | Provider | Service | Critical? |
|---|---|---|---|
| App database (Postgres) | Render | managed Postgres add-on | **YES** — primary data |
| Homework files (uploads) | Supabase | Storage bucket `homework-materials` (or `$SUPABASE_HOMEWORK_BUCKET`) | YES — student work |
| Auth + user metadata | Supabase | Auth table (mirrored into our `users` table) | YES |
| Sessions / transient | App memory + cookies | n/a | NO — recreatable |
| Static assets | Git | committed to repo | NO — rebuilt from source |

---

## Render Postgres backups

Render manages Postgres backups out of the box. Verify in dashboard:

1. Render → Database → **Backups** tab.
2. Confirm: **Daily** automated backups, **7-day** retention (Standard plan)
   or **30-day** retention (Pro plan and up).
3. Manual snapshot before risky deploys: dashboard → **Create Backup**.

### Restore drill (quarterly)

```bash
# 1. Spin up a *new* database from the latest backup in Render UI.
# 2. Get its DATABASE_URL from the new instance.
# 3. Locally, point a checkout of this repo at the restored DB:
DATABASE_URL=postgresql://... FLASK_APP=app.py flask db current
# Should print the alembic revision ID — confirms the schema loaded cleanly.

# 4. Spot-check a few user rows:
DATABASE_URL=postgresql://... python3 -c "
import os, app as a
with a.app.app_context():
    print('users:',  a.User.query.count())
    print('classes:', a.CourseClass.query.count())
    print('batches:', a.Batch.query.count())
    print('students:', a.StudentProfile.query.count())
"
# 5. If acceptable, swap the production DATABASE_URL to the restored
#    instance and redeploy. Otherwise destroy the new instance.
```

Document the result of each drill in `docs/RUNBOOKS/` (one file per
incident) — a backup that hasn't been restored is hope, not a backup.

---

## Supabase storage backups

The `homework-materials` bucket holds learner-uploaded files. Supabase
Storage does **not** version objects automatically.

### Mitigations

1. **Soft-delete in app code** — homework rows mark `deleted_at` instead
   of hard-removing the storage object. Files persist for at least
   30 days before any purge job runs.
2. **Weekly export** — run `scripts/backup_homework_storage.sh` (TODO:
   add this script) on a cron job to copy every object to an archive
   bucket on a different Supabase project.
3. **Customer self-service** — students can download their own homework
   via signed URLs at any time.

### Restore

To restore a single file:

1. Find the path: `homework-materials/<student-uuid>/<filename>`.
2. Download from the archive bucket.
3. Upload to the live bucket via the Supabase dashboard or SDK.

To restore a whole project (worst case): reverse-sync the archive
bucket into a fresh Supabase project, then point `SUPABASE_URL` /
`SUPABASE_SERVICE_KEY` at the new project and redeploy.

---

## Encryption keys & secrets

`FLASK_SECRET_KEY` rotation invalidates every active session and every
outstanding password-reset token. To rotate:

1. Generate: `python3 -c "import secrets; print(secrets.token_hex(32))"`
2. Set new value in Render env vars; trigger a redeploy.
3. Communicate to users that everyone is logged out.

The OAuth client secret, Gemini API key, Supabase service key, and
SMTP credentials are stored only in Render env vars and **must never**
be committed to git. The `.env` file is git-ignored; verify with
`git check-ignore .env`.

---

## What is NOT backed up

| Item | Why not | Recovery |
|---|---|---|
| Service worker cache | Per-device, transient | Auto-rebuilt on next visit |
| Limiter counters | In-memory or Redis, ephemeral | Self-heals after window |
| Logs | Render aggregates, 7-day retention | Pull early if needed for incident |

---

## Owner

Storage failures and DB restore drills are owned by the platform
maintainer. Update this doc whenever:

- A new persistent surface is added (e.g. Redis, S3 bucket).
- Backup cadence changes.
- The restore drill procedure changes.
