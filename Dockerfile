# =============================================================================
# TutorTrack AI — Dockerfile
# Multi-stage build for lean production images.
# =============================================================================

# ── Stage 1: Builder ──────────────────────────────────────────────────────────
# Install Python dependencies into a dedicated prefix so we can copy only
# the installed packages into the final image (keeps image small).
FROM python:3.12-slim AS builder

# System deps required at build time (compilers, headers)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libffi-dev \
    libssl-dev \
    libjpeg-dev \
    libpango1.0-dev \
    libcairo2-dev \
    libgdk-pixbuf-2.0-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /install

COPY requirements.txt .

# Install into an isolated prefix — not system-wide
RUN pip install --no-cache-dir --prefix=/install/packages -r requirements.txt


# ── Stage 2: Runtime ──────────────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

# Only runtime system libs (no compilers)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libffi8 \
    libjpeg62-turbo \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libcairo2 \
    libgdk-pixbuf-xlib-2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder stage
COPY --from=builder /install/packages /usr/local

WORKDIR /app

# Copy only the application source (see .dockerignore for exclusions)
COPY . .

# Create a non-root user for security
RUN addgroup --system tutortrack && adduser --system --ingroup tutortrack tutortrack
RUN chown -R tutortrack:tutortrack /app

# Allow WeasyPrint/Fontconfig to write its font cache
ENV XDG_CACHE_HOME=/app/.cache
RUN mkdir -p /app/.cache && chown -R tutortrack:tutortrack /app/.cache

USER tutortrack

# Expose the port Render / Cloud Run uses
EXPOSE 8080

# Healthcheck so orchestrators know when the app is ready
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/healthz')" || exit 1

# Gunicorn via shared config (preload_app, post_fork pool disposal, JSON logs).
# PORT drives the bind address in gunicorn_config.py; WEB_CONCURRENCY keeps
# the previous 4-worker sizing for container deployments.
ENV PORT=8080 \
    WEB_CONCURRENCY=4
CMD ["gunicorn", "-c", "gunicorn_config.py", "wsgi:app"]
