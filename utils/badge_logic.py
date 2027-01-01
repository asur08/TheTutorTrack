"""Badges a student earns: the trophy shelf on the student page and report card.

Each badge has a stable ``code``. Its row is created the first time anyone
earns it, from BADGE_CATALOGUE, so a new database needs no setup step.

Until January 2027 this module looked badges up by a column that did not
exist and saved a field the table does not have, so no badge was ever given.
"""
import datetime
import logging

from app import db, Badge, StudentBadge

logger = logging.getLogger(__name__)

# code -> (name, description, Material Symbols icon, criteria type)
BADGE_CATALOGUE = {
    "exam_ace": ("Exam Ace", "Full marks in a test.", "emoji_events", "exam"),
    "participation": ("Test Taker", "Sat a test set by the teacher.", "edit_note", "exam"),
    "early_bird": ("Early Bird", "Fee paid by the 10th of the month.", "alarm_on", "fee"),
    "first_three_stars": ("Chapter Master", "Three stars on a chapter.", "star", "quest"),
    "streak_7": ("Seven in a Row", "Came to 7 classes in a row.", "local_fire_department", "attendance"),
    "teacher_pick": ("Teacher's Pick", "Picked by the teacher for great work.", "workspace_premium", "quest"),
}


def _badge_for(code):
    """The Badge row for this code, created from the catalogue if missing."""
    badge = Badge.query.filter_by(code=code).first()
    if badge:
        return badge
    spec = BADGE_CATALOGUE.get(code)
    if not spec:
        return None
    name, description, icon, criteria = spec
    # An older row may carry the same name without a code: adopt it.
    badge = Badge.query.filter_by(name=name).first()
    if badge:
        badge.code = code
        return badge
    badge = Badge(code=code, name=name, description=description, icon_name=icon, criteria_type=criteria)
    db.session.add(badge)
    db.session.flush()
    return badge


def award_badge(student_profile_id, badge_code, commit=True):
    """Give a student a badge once. Returns True only when it is new."""
    if not student_profile_id:
        return False
    badge = _badge_for(badge_code)
    if not badge:
        logger.warning("Unknown badge code %r", badge_code)
        return False
    existing = StudentBadge.query.filter_by(
        student_profile_id=student_profile_id, badge_id=badge.id
    ).first()
    if existing:
        return False
    db.session.add(StudentBadge(
        student_profile_id=student_profile_id,
        badge_id=badge.id,
        awarded_at=datetime.datetime.now(datetime.UTC),
    ))
    if commit:
        db.session.commit()
    return True


def check_exam_badges(score_record):
    """Badges from a test mark. ``score_record`` is a Score row."""
    exam = getattr(score_record, "exam", None)
    total = getattr(exam, "total_marks", None)
    marks = getattr(score_record, "marks_obtained", None)
    award_badge(score_record.student_id, "participation")
    if total and marks is not None and marks >= total:
        award_badge(score_record.student_id, "exam_ace")


def check_fee_badges(ledger_record):
    """Early Bird: a confirmed fee paid by the 10th (India time)."""
    if getattr(ledger_record, "status", None) != "confirmed":
        return
    from app.utils import ist_now
    if ist_now().day <= 10:
        award_badge(ledger_record.student_id, "early_bird")


def check_quest_badges(student_profile_id, chapters, streak_days):
    """Badges from the Quest Map: three stars on a chapter, a 7-class streak.

    ``chapters`` is the list from services.quest_service.student_chapters.
    Commits once at the end if anything was new.
    """
    new = False
    if any(c.get("stars") == 3 for c in chapters):
        new = award_badge(student_profile_id, "first_three_stars", commit=False) or new
    if (streak_days or 0) >= 7:
        new = award_badge(student_profile_id, "streak_7", commit=False) or new
    if new:
        db.session.commit()
    return new
