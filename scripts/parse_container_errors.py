#!/usr/bin/env python3
"""
TutorTrack AI — Post-Deploy Container Log Analyser
====================================================
Run after every production deployment to scan Docker container logs for
real application errors, distinguishing them from known-benign startup noise.

Usage:
    python3 scripts/parse_container_errors.py [--since DURATION] [--container NAME]

Exit codes:
    0  No critical errors found (deploy is healthy)
    1  Critical errors detected (GitHub Actions step will fail)

Environment:
    PARSE_SINCE      Override default look-back window (default: 5m)
    CONTAINER_NAME   Override default container name (default: tutortrack_app)
"""

import json
import re
import subprocess
import sys
import os
import argparse
from dataclasses import dataclass, field
from typing import Optional


# ── Severity classification ────────────────────────────────────────────────────

# These patterns are known-benign and should never fail the build.
# They are startup races, idempotent DDL conflicts, or expected config warnings.
BENIGN_PATTERNS: list[re.Pattern] = [
    # Schema guard races during parallel gunicorn worker startup
    re.compile(r"\[schema-guard\].*UniqueViolation.*pg_type_typname_nsp_index", re.I),
    re.compile(r"\[schema-guard\].*UniqueViolation.*pg_class_relname_nsp_index", re.I),
    re.compile(r"\[schema-guard\].*duplicate key value violates unique constraint", re.I),
    re.compile(r"\[schema-guard\] create_all\(\) failed.*UniqueViolation", re.I),
    re.compile(r"\[schema-guard\] Failed to create index.*UniqueViolation", re.I),
    # Schema guard adding columns that already exist (idempotent, harmless)
    re.compile(r"\[schema-guard\] Added missing column", re.I),
    re.compile(r"\[schema-guard\] Ensured index", re.I),
    re.compile(r"\[schema-guard\] Created \d+ missing table", re.I),
    # Expected config warnings
    re.compile(r"Razorpay keys not configured", re.I),
    re.compile(r"flask-talisman not installed", re.I),
    re.compile(r"in-memory storage for tracking rate limits", re.I),
    re.compile(r"Using the in-memory storage", re.I),
    # Gunicorn control socket on non-root user (harmless)
    re.compile(r"Control server error.*Permission denied.*nonexistent", re.I),
    # Healthcheck probes from Dockerfile HEALTHCHECK
    re.compile(r'"GET / HTTP/1\.1" (200|302)', re.I),
    # SQLAlchemy background error reference links (not errors themselves)
    re.compile(r"Background on this error at: https://sqlalche\.me", re.I),
    # Schema guard reporting column institute_id missing during race (parallel workers)
    re.compile(r"\[schema-guard\] Failed to backfill student access tokens.*institute_id does not exist", re.I),
]

# These patterns always indicate a real, actionable application error.
CRITICAL_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("HTTP 500 response",         re.compile(r'"(?:GET|POST|PUT|DELETE|PATCH)\s+\S+\s+HTTP/\S+"\s+500\b')),
    ("Unhandled Python exception", re.compile(r"Exception on .+\[(?:GET|POST|PUT|DELETE|PATCH)\]")),
    ("AttributeError crash",       re.compile(r"AttributeError:")),
    ("Python traceback",           re.compile(r"^Traceback \(most recent call last\):$", re.MULTILINE)),
    ("OperationalError (DB)",      re.compile(r"OperationalError(?!.*schema-guard)", re.I)),
    ("IntegrityError (DB)",        re.compile(r"IntegrityError(?!.*schema-guard)", re.I)),
    ("UndefinedColumn (DB)",       re.compile(r"UndefinedColumn(?!.*schema-guard)", re.I)),
    ("UndefinedTable (DB)",        re.compile(r"UndefinedTable(?!.*schema-guard)", re.I)),
    ("Flask Internal Server Error", re.compile(r"Internal Server Error Traceback")),
    ("Worker crashed (gunicorn)",  re.compile(r"\[ERROR\] Worker with pid \d+ boosted past")),
    ("Worker timeout",             re.compile(r"\[CRITICAL\] WORKER TIMEOUT")),
    ("App startup failure",        re.compile(r"\[ERROR\] Failed to start")),
    ("ImportError",                re.compile(r"\bImportError\b|\bModuleNotFoundError\b")),
]


@dataclass
class Finding:
    line_number: int
    line: str
    reason: str
    severity: str = "CRITICAL"


@dataclass
class ParseResult:
    total_lines: int = 0
    findings: list[Finding] = field(default_factory=list)
    benign_suppressed: int = 0
    container: str = "tutortrack_app"
    since: str = "5m"

    @property
    def has_critical(self) -> bool:
        return len(self.findings) > 0


def fetch_logs(container: str, since: str) -> str:
    """Pull logs from the running Docker container."""
    try:
        result = subprocess.run(
            ["docker", "logs", container, "--since", since],
            capture_output=True, text=True, timeout=30
        )
        # Docker logs go to stderr by default
        return result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        print("ERROR: docker logs timed out after 30s", file=sys.stderr)
        sys.exit(2)
    except FileNotFoundError:
        print("ERROR: docker not found on PATH", file=sys.stderr)
        sys.exit(2)


def is_benign(line: str) -> bool:
    return any(p.search(line) for p in BENIGN_PATTERNS)


def access_log_status(line: str) -> Optional[int]:
    """The status if this is one of our JSON access-log lines, else None."""
    try:
        entry = json.loads(line[line.index("{"):])
        return int(entry["status"])
    except (ValueError, KeyError, TypeError):
        return None


def classify_line(line: str) -> Optional[str]:
    """Return the reason string if this line is a critical error, else None."""
    # Visitors choose the address and browser name in an access-log line, so
    # only its status counts.
    status = access_log_status(line)
    if status is not None:
        return "HTTP 500 response" if status >= 500 else None
    for reason, pattern in CRITICAL_PATTERNS:
        if pattern.search(line):
            return reason
    return None


def analyse(logs: str, container: str, since: str) -> ParseResult:
    result = ParseResult(container=container, since=since)
    lines = logs.splitlines()
    result.total_lines = len(lines)

    seen_tracebacks: set[int] = set()  # avoid double-reporting traceback groups

    for i, line in enumerate(lines):
        stripped = line.strip()[:4000]
        if not stripped:
            continue

        result.total_lines += 0  # already counted above

        if is_benign(stripped):
            result.benign_suppressed += 1
            continue

        reason = classify_line(stripped)
        if reason:
            # Skip duplicate traceback lines (only report the header)
            if reason == "Python traceback":
                if i in seen_tracebacks:
                    continue
                seen_tracebacks.add(i)
            result.findings.append(Finding(
                line_number=i + 1,
                line=stripped[:200],  # cap line length in report
                reason=reason,
            ))

    return result


def print_report(result: ParseResult) -> None:
    divider = "=" * 72
    print(divider)
    print("  TutorTrack AI — Post-Deploy Log Health Report")
    print(divider)
    print(f"  Container : {result.container}")
    print(f"  Window    : last {result.since}")
    print(f"  Lines     : {result.total_lines} scanned, {result.benign_suppressed} benign suppressed")
    print(divider)

    if not result.has_critical:
        print()
        print("  ✅  No critical errors detected. Deployment is healthy.")
        print()
        return

    print(f"\n  ❌  {len(result.findings)} critical issue(s) found:\n")
    for idx, f in enumerate(result.findings, 1):
        print(f"  [{idx}] Line {f.line_number}  ({f.reason})")
        print(f"       {f.line}")
        print()

    print(divider)
    print("  ACTION REQUIRED: Review the errors above and push a fix.")
    print(divider)
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyse TutorTrack container logs post-deploy.")
    parser.add_argument("--since",     default=os.environ.get("PARSE_SINCE", "5m"),
                        help="Docker --since duration (default: 5m)")
    parser.add_argument("--container", default=os.environ.get("CONTAINER_NAME", "tutortrack_app"),
                        help="Docker container name (default: tutortrack_app)")
    parser.add_argument("--file",      default=None,
                        help="Path to log file to analyse instead of running docker")
    parser.add_argument("--exit-zero", action="store_true",
                        help="Always exit 0 (report only, never fail CI)")
    args = parser.parse_args()

    if args.file:
        print(f"📋 Reading logs from file '{args.file}'…")
        try:
            with open(args.file, "r", encoding="utf-8", errors="replace") as f:
                logs = f.read()
        except Exception as e:
            print(f"ERROR: Could not read log file {args.file}: {e}", file=sys.stderr)
            sys.exit(2)
        container_label = os.path.basename(args.file)
    else:
        print(f"📋 Fetching logs for container '{args.container}' (last {args.since})…")
        logs = fetch_logs(args.container, args.since)
        container_label = args.container

    result = analyse(logs, container_label, args.since)
    print_report(result)

    if result.has_critical and not args.exit_zero:
        sys.exit(1)


if __name__ == "__main__":
    main()
