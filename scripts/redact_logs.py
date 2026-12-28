#!/usr/bin/env python3
"""Remove personal details and secrets from log lines (stdin to stdout)."""
import re
import sys

RULES = [
    (re.compile(r"\[parameters: .*"), "[parameters removed]"),
    (re.compile(r"(DETAIL:|Failing row contains).*"), r"\1 [removed]"),
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "[email]"),
    (re.compile(r"(/portal/p/|/portal/parent/|/reset-password/|/parent-consent/|/confirm-child/|/join/|/confirm-email/)[^\s/?\"']+"),
     r"\1[token]"),
    (re.compile(r"(?i)\b(authorization\W{1,4}).*"), r"\1[secret]"),
    (re.compile(r"(?i)\b(token|secret|password|api_?key|otp|pin|code|bearer)(\W{1,4})[\w.+/=-]{4,}"),
     r"\1\2[secret]"),
    (re.compile(r"\+?\d(?:[ -]?\d){9,14}\b"), "[number]"),
    (re.compile(r"\b(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[\w-]{24,}\b"), "[token]"),
]


def redact(line: str) -> str:
    for pattern, replacement in RULES:
        line = pattern.sub(replacement, line)
    return line


if __name__ == "__main__":
    for raw in sys.stdin:
        sys.stdout.write(redact(raw))
