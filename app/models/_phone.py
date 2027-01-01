"""Stored last-10-digit phone numbers (plan F7).

Phone sign-in and the parent lookup used to read every account and compare
digits in Python. Each phone column now has a ``*_last10`` partner holding
the number's last 10 digits (or None), kept in step by the listeners below,
so a lookup is one indexed query.
"""
import re

from sqlalchemy import event


def phone_last10(value):
    """The last 10 digits of a phone number, or None if it has fewer."""
    digits = re.sub(r"[^0-9]", "", value or "")
    return digits[-10:] if len(digits) >= 10 else None


def keep_in_step(model, source, target):
    """Fill ``target`` from ``source`` whenever a row is saved."""

    def _sync(_mapper, _connection, row):
        setattr(row, target, phone_last10(getattr(row, source)))

    event.listen(model, "before_insert", _sync)
    event.listen(model, "before_update", _sync)
