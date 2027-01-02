"""
Gunicorn config.

`preload_app=True` (O4 fix): the WSGI module is imported ONCE in the
master before workers fork. Without it, every worker re-imports `app`
and re-runs any startup-time code (migrations, cache priming, etc.),
which has bitten us before with concurrent migration runs.

Works for both Render and Hetzner deployments.
"""
import json
import os
import re

from gunicorn.glogging import Logger

wsgi_app = "wsgi:app"

# PORT is injected by Render; on Hetzner the .env sets it (default 8000).
bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"

# Override with WEB_CONCURRENCY for production tuning.
# Bumped from 2x2 (4 slots) to 3x4 (12 slots): the old pool was so small that a
# few stalled external calls (SMTP/OAuth) exhausted every slot and 524'd the
# whole site. More slots + bounded I/O (socket timeout, async email) keeps the
# site responsive while a single request is slow.
workers = int(os.environ.get('WEB_CONCURRENCY', '3'))
threads = int(os.environ.get('WEB_THREADS', '4'))

# Critical: preload before fork so per-worker init doesn't repeat.
preload_app = True

# Recycle workers periodically to bound memory leaks.
max_requests = 1000
max_requests_jitter = 100

# Must stay UNDER Cloudflare's 100s edge timeout. At 120s Cloudflare returned a
# silent 524 while the worker kept grinding; at 45s the worker is recycled first
# and the client gets a real error/stack trace (logged + Sentry) instead.
timeout = int(os.environ.get('WEB_TIMEOUT', '45'))
graceful_timeout = 30
keepalive = 5

accesslog = "-"
errorlog = "-"
loglevel = os.environ.get('GUNICORN_LOG_LEVEL', 'info')

# Structured access log — works with journald on Hetzner and Render's log aggregator.
access_log_format = (
    '{"remote":"%(h)s","method":"%(m)s","path":"%(U)s","query":"%(q)s",'
    '"status":%(s)s,"bytes":%(b)s,"referer":"%(f)s","ua":"%(a)s",'
    '"latency_ms":%(D)s}'
)


# These addresses work like passwords, so the log must not hold them.
_SECRET_PATH = re.compile(
    r"(/portal/p/|/api/portal/parent/|/reset-password/|/auth/parent-consent/|/auth/confirm-child/|/institute/join/"
    r"|/settings/confirm-email/)[^/?#]+")


class PrivateLogger(Logger):
    """Access log without secret links, queries or full referers."""

    def atoms(self, resp, req, environ, request_time):
        atoms = super().atoms(resp, req, environ, request_time)
        atoms["U"] = _SECRET_PATH.sub(r"\1***", atoms.get("U") or "")
        atoms["q"] = "***" if atoms.get("q") else ""
        atoms["f"] = _SECRET_PATH.sub(r"\1***", (atoms.get("f") or "-").split("?")[0])
        for key in ("U", "f", "a", "m", "h"):
            # Gunicorn escapes the quotes itself when it writes the line.
            atoms[key] = json.dumps(str(atoms.get(key) or ""))[1:-1].replace('\\"', '"')
        atoms["r"] = f'{atoms.get("m")} {atoms["U"]}'
        return atoms


logger_class = PrivateLogger


def post_fork(server, worker):
    """Discard DB connections inherited from the preloaded master.

    With preload_app=True the schema guards in create_app() touch db.engine
    in the master, so its pool holds open sockets at fork time. Sharing one
    socket across processes corrupts the wire protocol (random SSL/protocol
    errors). dispose(close=False) drops the inherited pool without closing
    the master's file descriptors.
    """
    try:
        from wsgi import app
        from app.extensions import db

        with app.app_context():
            db.engine.dispose(close=False)
        worker.log.info("post_fork: disposed inherited SQLAlchemy pool")
    except Exception as exc:  # never block worker boot on cleanup
        worker.log.warning("post_fork: engine dispose skipped: %s", exc)
