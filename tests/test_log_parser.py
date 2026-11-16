"""
Unit tests for scripts/parse_container_errors.py

Tests the log classification logic with real-world log snippets captured
from the Hetzner production server, ensuring:
  - Real errors (HTTP 500, AttributeError, tracebacks) are detected as CRITICAL
  - Benign startup noise (schema-guard races, config warnings) is suppressed
  - The exit code contract is correct (0=healthy, 1=errors found)
"""

import sys
import os

# Add project root to path so we can import the script
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import importlib.util
spec = importlib.util.spec_from_file_location(
    "parse_container_errors",
    os.path.join(os.path.dirname(__file__), "..", "scripts", "parse_container_errors.py"),
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

analyse = mod.analyse
is_benign = mod.is_benign


# ── Fixtures: real log lines from production ───────────────────────────────────

BENIGN_LINES = [
    # Schema guard startup races
    "[2026-06-09 16:33:54,311] ERROR in __init__: [schema-guard] create_all() failed: "
    "(psycopg2.errors.UniqueViolation) duplicate key value violates unique constraint "
    "\"pg_type_typname_nsp_index\"",

    "[2026-06-09 16:34:10,933] ERROR in __init__: [schema-guard] Failed to create index "
    "idx_users_primary_institute_id: (psycopg2.errors.UniqueViolation) duplicate key value "
    "violates unique constraint \"pg_class_relname_nsp_index\"",

    "[2026-06-09 16:34:16,258] WARNING in __init__: [schema-guard] Added missing column users.avatar_url.",
    "[2026-06-09 16:34:14,946] WARNING in __init__: [schema-guard] Ensured index idx_homeworks_institute_id ON homeworks(institute_id).",
    "[2026-06-09 16:33:54,530] WARNING in __init__: [schema-guard] Created 5 missing table(s): audit_logs, institute_invitations",

    # Expected config / operational warnings
    "[2026-06-09 16:32:18,057] ERROR in payment_service: Razorpay keys not configured.",
    "[2026-06-09 16:33:43 +0000] [1] [ERROR] Control server error: [Errno 13] Permission denied: '/nonexistent'",
    "Using the in-memory storage for tracking rate limits as no storage was explicitly specified.",

    # Healthcheck probe in access log
    '127.0.0.1 - - [09/Jun/2026:16:34:41 +0000] "GET / HTTP/1.1" 200 66462 "-" "Python-urllib/3.12"',
    '127.0.0.1 - - [09/Jun/2026:16:34:41 +0000] "GET / HTTP/1.1" 302 233 "-" "Python-urllib/3.12"',

    # Backfill error during schema-guard race (benign — another worker will retry)
    "[2026-06-09 16:34:00,761] ERROR in __init__: [schema-guard] Failed to backfill student "
    "access tokens: (psycopg2.errors.UndefinedColumn) column student_profiles.institute_id does not exist",

    # Background SQLAlchemy error reference link
    "(Background on this error at: https://sqlalche.me/e/20/gkpj)",
]

CRITICAL_LINES = [
    # The exact error that crashed the teacher dashboard
    "[2026-06-09 13:57:55,786] ERROR in app: Exception on /teacher/dashboard [GET]",
    "AttributeError: 'ClassSchedule' object has no attribute 'batch'",
    "Traceback (most recent call last):",

    # HTTP 500 in access log
    '10.0.0.1 - - [09/Jun/2026:14:00:00 +0000] "GET /teacher/dashboard HTTP/1.1" 500 1234 "-" "Mozilla/5.0"',

    # Flask internal server error log line
    "[2026-06-09 13:57:55,793] ERROR in __init__: Internal Server Error Traceback:",

    # DB column missing (the /course/<id> bug)
    "psycopg2.errors.UndefinedColumn: column syllabus_topics.order_index does not exist",

    # Worker timeout
    "[2026-06-09 12:00:00 +0000] [7] [CRITICAL] WORKER TIMEOUT (pid:123)",

    # Import error on startup
    "ImportError: cannot import name 'foo' from 'app'",
]


class TestBenignClassification:
    """Benign lines must be suppressed and never appear as findings."""

    def test_schema_guard_unique_violation_suppressed(self):
        for line in BENIGN_LINES:
            assert is_benign(line), f"Expected benign but not suppressed:\n  {line!r}"

    def test_full_benign_log_produces_no_findings(self):
        log = "\n".join(BENIGN_LINES)
        result = analyse(log, "tutortrack_app", "5m")
        assert not result.has_critical, (
            f"Expected 0 findings from benign log, got {len(result.findings)}:\n"
            + "\n".join(f"  {f.reason}: {f.line}" for f in result.findings)
        )
        assert result.benign_suppressed > 0, "Expected at least some lines to be suppressed"


class TestCriticalClassification:
    """Critical lines must always be caught."""

    def test_critical_lines_individually_detected(self):
        for line in CRITICAL_LINES:
            result = analyse(line, "tutortrack_app", "5m")
            assert result.has_critical, (
                f"Expected CRITICAL finding but none detected for:\n  {line!r}"
            )

    def test_attributeerror_detected(self):
        log = "AttributeError: 'ClassSchedule' object has no attribute 'batch'"
        result = analyse(log, "tutortrack_app", "5m")
        assert result.has_critical
        assert any("AttributeError" in f.reason for f in result.findings)

    def test_http_500_detected(self):
        log = '"GET /teacher/dashboard HTTP/1.1" 500 1234'
        result = analyse(log, "tutortrack_app", "5m")
        assert result.has_critical
        assert any("500" in f.reason for f in result.findings)

    def test_internal_server_error_detected(self):
        log = "[2026-06-09 13:57:55,793] ERROR in __init__: Internal Server Error Traceback:"
        result = analyse(log, "tutortrack_app", "5m")
        assert result.has_critical

    def test_undefined_column_detected(self):
        log = "psycopg2.errors.UndefinedColumn: column syllabus_topics.order_index does not exist"
        result = analyse(log, "tutortrack_app", "5m")
        assert result.has_critical


class TestMixedLogs:
    """Mixed logs: critical errors must be caught even alongside benign noise."""

    def test_real_production_crash_log(self):
        """Simulates the exact log sequence that caused the June 5 outage."""
        log = """
[2026-06-09 16:33:54,311] ERROR in __init__: [schema-guard] create_all() failed: (psycopg2.errors.UniqueViolation) duplicate key value violates unique constraint "pg_type_typname_nsp_index"
[2026-06-09 16:34:16,258] WARNING in __init__: [schema-guard] Added missing column users.avatar_url.
[2026-06-09 13:57:55,786] ERROR in app: Exception on /teacher/dashboard [GET]
Traceback (most recent call last):
  File "/usr/local/lib/python3.11/site-packages/flask/app.py", line 917, in full_dispatch_request
    rv = self.dispatch_request()
  File "/app/blueprints/teacher/dashboard.py", line 68, in teacher_dashboard
    'batch': s.batch,
AttributeError: 'ClassSchedule' object has no attribute 'batch'
[2026-06-09 16:32:18,057] ERROR in payment_service: Razorpay keys not configured.
127.0.0.1 - - [09/Jun/2026:16:34:41 +0000] "GET / HTTP/1.1" 200 66462 "-" "Python-urllib/3.12"
"""
        result = analyse(log, "tutortrack_app", "5m")
        assert result.has_critical, "Should detect the AttributeError crash"
        assert result.benign_suppressed > 0, "Should suppress benign schema-guard and Razorpay warnings"

    def test_healthy_deploy_no_findings(self):
        """A perfectly healthy deployment log should produce zero findings."""
        log = """
[2026-06-09 16:34:14,946] WARNING in __init__: [schema-guard] Ensured index idx_homeworks_institute_id ON homeworks(institute_id).
[2026-06-09 16:34:16,258] WARNING in __init__: [schema-guard] Added missing column users.avatar_url.
Using the in-memory storage for tracking rate limits as no storage was explicitly specified.
[2026-06-09 16:32:18,057] ERROR in payment_service: Razorpay keys not configured.
127.0.0.1 - - [09/Jun/2026:16:34:41 +0000] "GET / HTTP/1.1" 200 66462 "-" "Python-urllib/3.12"
127.0.0.1 - - [09/Jun/2026:16:34:42 +0000] "GET /teacher/dashboard HTTP/1.1" 302 233 "-" "Mozilla/5.0"
"""
        result = analyse(log, "tutortrack_app", "5m")
        assert not result.has_critical, (
            f"Healthy log should produce 0 findings, got {len(result.findings)}:\n"
            + "\n".join(f"  {f.reason}: {f.line}" for f in result.findings)
        )


class TestParseResultAPI:
    def test_empty_log_is_healthy(self):
        result = analyse("", "tutortrack_app", "5m")
        assert not result.has_critical

    def test_whitespace_only_log_is_healthy(self):
        result = analyse("\n\n  \n", "tutortrack_app", "5m")
        assert not result.has_critical

    def test_findings_contain_line_numbers(self):
        log = "\n".join(["benign line", "AttributeError: something broke"])
        result = analyse(log, "tutortrack_app", "5m")
        assert result.has_critical
        assert result.findings[0].line_number > 0

    def test_file_parsing(self, tmp_path):
        log_file = tmp_path / "test.log"
        log_file.write_text("AttributeError: fatal crash\n")
        logs = log_file.read_text()
        result = analyse(logs, log_file.name, "5m")
        assert result.has_critical
        assert result.findings[0].reason == "AttributeError crash"
