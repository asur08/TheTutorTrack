"""When to remind a parent about an unpaid fee (audit point 6).

Before, the daily n8n job reminded every unpaid fee every morning, with no
end. Now each fee gets at most three reminders: 3, 7 and 14 days after its
due date. If a day is missed (n8n down), the next run catches up, but never
sends two reminders closer together than the schedule allows.
"""
from __future__ import annotations

import datetime

REMINDER_DAYS = (3, 7, 14)
MAX_REMINDERS = len(REMINDER_DAYS)


def effective_due_date(ledger) -> datetime.date | None:
    if ledger.due_date:
        return ledger.due_date
    if ledger.created_at:
        return ledger.created_at.date()
    return None


def is_due_for_reminder(ledger, today: datetime.date) -> bool:
    if ledger.status != "unpaid":
        return False
    sent = ledger.reminder_count or 0
    if sent >= MAX_REMINDERS:
        return False
    due = effective_due_date(ledger)
    if due is None:
        return False
    if (today - due).days < REMINDER_DAYS[sent]:
        return False
    if sent and ledger.last_reminded_at:
        gap = REMINDER_DAYS[sent] - REMINDER_DAYS[sent - 1]
        if (today - ledger.last_reminded_at.date()).days < gap:
            return False
    return True


def record_reminder(ledger, now: datetime.datetime) -> None:
    ledger.reminder_count = (ledger.reminder_count or 0) + 1
    ledger.last_reminded_at = now
