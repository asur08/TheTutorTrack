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
