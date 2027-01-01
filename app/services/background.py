"""Run slow work after the response has gone back to the browser.

Teachers used to wait while the server sent one WhatsApp message per student
(each allowed up to 15 seconds), and a big class could hit gunicorn's
45-second limit, which kills the request halfway (audit points 4 and 9).

``run_in_background(fn, *args)`` hands ``fn`` to a small thread pool in the
same worker process, inside its own app context and database session. Pass
plain values (ids, strings, lists and dicts of them), never ORM objects from
the request: those belong to the request's session.

Saved jobs (plan B4)
--------------------
Jobs used to live only in memory, so a deploy or restart dropped the queued
ones without a trace. Now each job is first saved as a ``BackgroundJob`` row,
then run on the thread pool:

* success marks it ``done``;
* an exception marks it ``retry`` with a later ``run_after`` (5 minutes,
  then 30), and after ``MAX_ATTEMPTS`` tries marks it ``failed``;
* a job cut off by a restart stays ``pending`` or ``running``; after
  ``PENDING_STALE_AFTER`` (never started) or ``RUNNING_STALE_AFTER`` (longer
  than any job may run; monthly reports may take 30 minutes) it counts as
  lost and is retried.

``process_due_jobs()`` runs the retries. ``scripts/run_due_jobs.py`` calls it
every 5 minutes from the ``tutortrack-jobs.timer`` systemd timer.

``run_each_in_background(fn, items, *before)`` saves one job per item, calling
``fn(*before, [item])``, so a retry resends one message, never a whole class.

Notes
-----
* The pool is created on first use, so each gunicorn worker (forked after
  ``preload_app``) gets its own.
* Under tests (``TESTING``) the job runs immediately in the request, so tests
  stay deterministic. ``run_in_background`` returns ``False`` in that case.
* Only functions in this app's own packages can be saved and run later.
"""
from __future__ import annotations

import datetime
import importlib
import json
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor

from flask import current_app

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
RETRY_DELAYS = (datetime.timedelta(minutes=5), datetime.timedelta(minutes=30))
PENDING_STALE_AFTER = datetime.timedelta(minutes=10)
RUNNING_STALE_AFTER = datetime.timedelta(minutes=45)
_ALLOWED_PREFIXES = ("services.", "blueprints.", "app.")

_executor: ThreadPoolExecutor | None = None
_executor_pid: int | None = None
_lock = threading.Lock()


def _now() -> datetime.datetime:
    return datetime.datetime.utcnow()


def _get_executor() -> ThreadPoolExecutor:
    global _executor, _executor_pid
    with _lock:
        if _executor is None or _executor_pid != os.getpid():
            _executor = ThreadPoolExecutor(
                max_workers=int(os.environ.get("BACKGROUND_WORKERS", "2")),
                thread_name_prefix="tt-background",
            )
            _executor_pid = os.getpid()
        return _executor


def _func_path(fn) -> str | None:
    module = getattr(fn, "__module__", "") or ""
    name = getattr(fn, "__qualname__", "") or ""
    if not module.startswith(_ALLOWED_PREFIXES) or not name or "<" in name or "." in name:
        return None
    return f"{module}:{name}"


def _resolve(path: str):
    module, _, name = path.partition(":")
    if not module.startswith(_ALLOWED_PREFIXES) or not name or "." in name:
        raise ValueError(f"Not a job function: {path}")
    return getattr(importlib.import_module(module), name)


def save_job(fn, args=(), kwargs=None):
    """Save a job row and return its id, or None if it can't be saved (a
    function outside the app, or values that aren't plain JSON)."""
    from app.extensions import db
    from app.models import BackgroundJob

    path = _func_path(fn)
    if path is None:
        return None
    payload = {"args": list(args), "kwargs": dict(kwargs or {})}
    try:
        payload = json.loads(json.dumps(payload))
    except (TypeError, ValueError):
        logger.warning("Background job %s has values that can't be saved; running unsaved", path)
        return None
    job = BackgroundJob(func=path, args=payload, status="pending", attempts=0)
    try:
        db.session.add(job)
        db.session.commit()
    except Exception:  # noqa: BLE001 — never let saving block the work itself
        logger.exception("Could not save background job %s; running unsaved", path)
        db.session.rollback()
        return None
    return job.id


def _claim(job_id, expected_status, expected_updated_at=None) -> bool:
    """Mark the job running if nobody else did first."""
    from app.extensions import db
    from app.models import BackgroundJob

    query = BackgroundJob.query.filter(
        BackgroundJob.id == job_id, BackgroundJob.status == expected_status,
    )
    if expected_updated_at is not None:
        query = query.filter(BackgroundJob.updated_at == expected_updated_at)
    claimed = query.update(
        {"status": "running", "attempts": BackgroundJob.attempts + 1, "updated_at": _now()},
        synchronize_session=False,
    )
    db.session.commit()
    return claimed == 1


def _finish(job_id, error: BaseException | None) -> None:
    from app.extensions import db
    from app.models import BackgroundJob

    job = db.session.get(BackgroundJob, job_id)
    if job is None:
        return
    db.session.refresh(job)
    job.updated_at = _now()
    if error is None:
        job.status = "done"
        job.last_error = None
        job.run_after = None
    else:
        job.last_error = f"{type(error).__name__}: {error}"[:500]
        if job.attempts >= MAX_ATTEMPTS:
            job.status = "failed"
            logger.error("Background job %s (%s) failed for good: %s",
                         job.id, job.func, job.last_error)
        else:
            job.status = "retry"
            delay = RETRY_DELAYS[min(job.attempts - 1, len(RETRY_DELAYS) - 1)]
            job.run_after = _now() + delay
    db.session.commit()


def run_saved_job(job_id, *, expected_status="pending", expected_updated_at=None) -> bool:
    """Run one saved job in the current app context. Returns True on success."""
    from app.extensions import db
    from app.models import BackgroundJob

    if not _claim(job_id, expected_status, expected_updated_at):
        return False
    job = db.session.get(BackgroundJob, job_id)
    db.session.refresh(job)
    func, payload = job.func, (job.args or {})
    try:
        fn = _resolve(func)
        fn(*payload.get("args", []), **payload.get("kwargs", {}))
    except Exception as exc:  # noqa: BLE001 — record it and keep going
        logger.exception("Background job %s (%s) raised", job_id, func)
        try:
            db.session.rollback()
        except Exception:  # noqa: BLE001
            pass
        _finish(job_id, exc)
        return False
    _finish(job_id, None)
    return True


def _run_with_context(app, fn, args, kwargs, job_id=None):
    from app.extensions import db

    with app.app_context():
        try:
            if job_id is not None:
                run_saved_job(job_id)
            else:
                fn(*args, **kwargs)
        except Exception:  # noqa: BLE001 — log and keep the pool alive
            logger.exception("Background job %s failed", getattr(fn, "__name__", fn))
            try:
                db.session.rollback()
            except Exception:  # noqa: BLE001
                pass
        finally:
            db.session.remove()


def runs_inline() -> bool:
    """True when jobs run inside the request (tests)."""
    app = current_app._get_current_object()
    return bool(app.config.get("TESTING")) and not app.config.get("BACKGROUND_JOBS_THREADED")


def run_in_background(fn, *args, **kwargs) -> bool:
    """Start ``fn(*args, **kwargs)`` after the request. Returns True if it was
    queued on a thread, False if it ran inline (tests)."""
    app = current_app._get_current_object()
    if runs_inline():
        fn(*args, **kwargs)
        return False
    job_id = save_job(fn, args, kwargs)
    _get_executor().submit(_run_with_context, app, fn, args, kwargs, job_id)
    return True


def run_each_in_background(fn, items, *before) -> bool:
    """Save and start one job per item: ``fn(*before, [item], strict=True)``.

    ``strict=True`` asks the sender to raise when its one message fails, so
    the job is retried alone. Returns True if queued, False if it ran inline
    (tests), where ``fn(*before, items)`` runs once for all items."""
    items = list(items or [])
    if runs_inline():
        fn(*before, items)
        return False
    for item in items:
        run_in_background(fn, *before, [item], strict=True)
    return True


def process_due_jobs(limit: int = 50) -> dict:
    """Run jobs waiting for a retry and jobs lost to a restart.

    Returns counts: {"ran", "succeeded", "failed_for_good"}.
    """
    from app.extensions import db
    from app.models import BackgroundJob

    now = _now()
    due = (
        BackgroundJob.query.filter(
            db.or_(
                db.and_(BackgroundJob.status == "retry", BackgroundJob.run_after <= now),
                db.and_(BackgroundJob.status == "pending",
                        BackgroundJob.updated_at <= now - PENDING_STALE_AFTER),
                db.and_(BackgroundJob.status == "running",
                        BackgroundJob.updated_at <= now - RUNNING_STALE_AFTER),
            )
        )
        .order_by(BackgroundJob.id)
        .limit(limit)
        .all()
    )
    work = [(j.id, j.status, j.updated_at, j.attempts) for j in due]
    counts = {"ran": 0, "succeeded": 0, "failed_for_good": 0}
    for job_id, status, updated_at, attempts in work:
        if status != "retry" and attempts >= MAX_ATTEMPTS:
            # Lost again after its last try: stop here.
            job = db.session.get(BackgroundJob, job_id)
            job.status = "failed"
            job.last_error = (job.last_error or "Stopped by a restart")[:500]
            job.updated_at = now
            db.session.commit()
            counts["failed_for_good"] += 1
            continue
        counts["ran"] += 1
        if run_saved_job(job_id, expected_status=status, expected_updated_at=updated_at):
            counts["succeeded"] += 1
        else:
            refreshed = db.session.get(BackgroundJob, job_id)
            if refreshed is not None and refreshed.status == "failed":
                counts["failed_for_good"] += 1
    return counts


def failed_job_count(days: int = 30) -> int:
    """How many jobs failed for good in the last ``days`` days."""
    from app.models import BackgroundJob

    since = _now() - datetime.timedelta(days=days)
    return BackgroundJob.query.filter(
        BackgroundJob.status == "failed", BackgroundJob.updated_at >= since,
    ).count()
