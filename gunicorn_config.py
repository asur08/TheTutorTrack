"""
Gunicorn config.

`preload_app=True` (O4 fix): the WSGI module is imported ONCE in the
master before workers fork. Without it, every worker re-imports `app`
and re-runs any startup-time code (migrations, cache priming, etc.),
which has bitten us before with concurrent migration runs.

Works for both Render and Hetzner deployments.
"""
import os

wsgi_app = "wsgi:app"

# PORT is injected by Render; on Hetzner the .env sets it (default 8000).
bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"

# Override with WEB_CONCURRENCY for production tuning.
workers = int(os.environ.get('WEB_CONCURRENCY', '2'))
threads = int(os.environ.get('WEB_THREADS', '2'))

# Critical: preload before fork so per-worker init doesn't repeat.
preload_app = True

# Recycle workers periodically to bound memory leaks.
max_requests = 1000
max_requests_jitter = 100

timeout = 120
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
