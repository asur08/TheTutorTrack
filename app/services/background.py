"""Run slow work after the response has gone back to the browser.

Teachers used to wait while the server sent one WhatsApp message per student
(each allowed up to 15 seconds), and a big class could hit gunicorn's
45-second limit, which kills the request halfway (audit points 4 and 9).

``run_in_background(fn, *args)`` hands ``fn`` to a small thread pool in the
same worker process, inside its own app context and database session. Pass
plain values (ids, strings), never ORM objects from the request: those belong
to the request's session.

Notes
-----
* The pool is created on first use, so each gunicorn worker (forked after
  ``preload_app``) gets its own.
* When a worker is recycled or restarted, gunicorn waits up to
  ``graceful_timeout`` for running jobs. Callers save their records *before*
  sending, so a cut-off never leaves a message sent with no record.
* Under tests (``TESTING``) the job runs immediately in the request, so tests
  stay deterministic. ``run_in_background`` returns ``False`` in that case.
"""
from __future__ import annotations

import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor

from flask import current_app

logger = logging.getLogger(__name__)

_executor: ThreadPoolExecutor | None = None
_executor_pid: int | None = None
_lock = threading.Lock()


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


def _run_with_context(app, fn, args, kwargs):
    from app.extensions import db

    with app.app_context():
        try:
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
    _get_executor().submit(_run_with_context, app, fn, args, kwargs)
    return True
