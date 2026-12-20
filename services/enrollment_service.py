"""
Enrollment Service — single source of truth for all student enrollment operations.

Previously duplicated across:
  - blueprints/teacher.py      (add_student, add_student_to_batch, bulk_onboard,
                                 link_student_by_code, approve_request, reject_request,
                                 delete_student_from_roster)
  - blueprints/whatsapp_api.py (receive_whatsapp AWAITING_PARENT_EMAIL step)
  - blueprints/auth.py         (parent login via family_access_code lookup)

All functions are DB-only (no Flask request/response objects).
Routes stay thin: validate input, call service, flash/redirect.
"""

from __future__ import annotations

import csv
import datetime
import io
import logging
import secrets
from typing import Optional

import sqlalchemy.exc

from app import (
    Batch,
    CourseClass,
    Enrollment,
    Student,
    StudentProfile,
    StudentRoster,
    User,
    _generate_family_code,
    db,
)
from app.helpers import safe_commit
from app.plan_limits import can_add_student

logger = logging.getLogger(__name__)


def _resolve_parent_user_id(parent_phone: Optional[str]) -> Optional[int]:
    """Find the existing User whose *verified* phone is exactly parent_phone.

    SEC-C2: this used to be a "contains" match on phone OR email, so a teacher
    could type a few digits and link a student to any account (then log in as
    it with the student's Family Access Code). Now: full 10-digit number,
    exact match on the last 10 digits, verified phones only, never email.
    """
    if not parent_phone:
        return None
    import re
    clean = re.sub(r"[^0-9]", "", parent_phone)
    if len(clean) < 10:
        return None
    ten_digit = clean[-10:]
    candidates = User.query.filter(
        User.phone_number.isnot(None),
        User.phone_number.like(f"%{ten_digit}"),
    ).all()
    for user in candidates:
        digits = re.sub(r"[^0-9]", "", user.phone_number or "")
        if digits[-10:] == ten_digit and getattr(user, "phone_verified", False):
            return user.id
    return None


# ---------------------------------------------------------------------------
# Batch-based enrollment (StudentProfile — newer model)
# ---------------------------------------------------------------------------

def enroll_student_to_batch(
    teacher: User,
    batch: Batch,
    name: str,
    age: Optional[int] = None,
    parent_phone: Optional[str] = None,
) -> tuple[StudentProfile, str]:
    """
    Create a new StudentProfile in *batch* on behalf of *teacher*.

    Returns:
        (StudentProfile, family_code) on success.

    Raises:
        ValueError: plan limit hit, duplicate name, or DB commit failure.
    """
    allowed, reason = can_add_student(teacher)
    if not allowed:
        raise ValueError(reason)

    name = name.strip()
    if not name:
        raise ValueError("Student name is required.")

    existing = StudentProfile.query.filter_by(batch_id=batch.id, name=name).first()
    if existing:
        raise ValueError(f'Student "{name}" is already enrolled in this batch.')

    family_code = _generate_family_code()
    access_token = secrets.token_urlsafe(24)
    parent_id = _resolve_parent_user_id(parent_phone)
    sp = StudentProfile(
        name=name,
        age=age,
        batch_id=batch.id,
        parent_id=parent_id,
        parent_phone=parent_phone or None,
        access_token=access_token,
        family_access_code=family_code,
        account_status="pending",
        institute_id=teacher.primary_institute_id,
    )
    db.session.add(sp)

    if not safe_commit(f'Student "{name}" added. Share Family Code: {family_code}'):
        raise ValueError("Database error while saving student. Please try again.")

    return sp, family_code


# ---------------------------------------------------------------------------
# Course-based enrollment (Student — legacy model)
# ---------------------------------------------------------------------------

def enroll_student_to_course(
    teacher: User,
    course: CourseClass,
    name: str,
    roll_number: str = "",
    parent_phone: str = "",
) -> tuple[Student, str]:
    """
    Create a new Student in the legacy *course* model on behalf of *teacher*,
    and ensure a corresponding StudentProfile with family_access_code and
    access_token is created in the class batch.

    Returns:
        (Student, family_code) on success.

    Raises:
        ValueError: plan limit hit, duplicate name, or DB commit failure.
    """
    allowed, reason = can_add_student(teacher)
    if not allowed:
        raise ValueError(reason)

    name = name.strip()
    if not name:
        raise ValueError("Student name is required.")

    existing = Student.query.filter_by(course_id=course.id, name=name).first()
    if existing:
        raise ValueError(f'Student "{name}" is already enrolled in this class.')

    # Ensure a batch exists for the course to link the modern StudentProfile
    batch = course.batches[0] if course.batches else None
    if not batch:
        batch = Batch(
            name="Main Batch",
            course_class_id=course.id,
            institute_id=teacher.primary_institute_id,
        )
        db.session.add(batch)
        db.session.flush()

    student = Student(
        name=name,
        roll_number=roll_number,
        parent_phone=parent_phone,
        course_id=course.id,
    )
    db.session.add(student)

    family_code = _generate_family_code()
    access_token = secrets.token_urlsafe(24)
    parent_id = _resolve_parent_user_id(parent_phone)
    sp = StudentProfile(
        name=name,
        batch_id=batch.id,
        parent_id=parent_id,
        parent_phone=parent_phone or None,
        access_token=access_token,
        family_access_code=family_code,
        account_status="pending",
        institute_id=teacher.primary_institute_id,
    )
    db.session.add(sp)

    if not safe_commit(f'Student "{name}" added. Share Family Code: {family_code}'):
        raise ValueError("Database error while saving student. Please try again.")

    return student, family_code


# ---------------------------------------------------------------------------
# Bulk CSV enrollment
# ---------------------------------------------------------------------------

def bulk_enroll_from_csv(
    teacher: User,
    batch: Batch,
    file_stream: io.BytesIO,
) -> tuple[int, int, bool, str]:
    """
    Parse a CSV upload and batch-create StudentProfiles.

    CSV format: column 0 = name, column 1 = age (optional).
    Header row is auto-detected and skipped.

    Returns:
        (success_count, skipped_count, limit_reached, reason)

    Raises:
        ValueError: empty file, bad CSV format.
        RuntimeError: DB commit failure.
    """
    try:
        stream = io.StringIO(
            file_stream.read().decode("utf-8-sig"), newline=None
        )
    except UnicodeDecodeError as exc:
        raise ValueError("CSV file encoding error. Please save as UTF-8.") from exc

    csv_reader = csv.reader(stream)
    header = next(csv_reader, None)
    if not header:
        raise ValueError("The CSV file is empty.")

    rows: list[list[str]] = []
    h0 = str(header[0]).lower().strip()
    if not ("name" in h0 or "roll" in h0 or "student" in h0):
        rows.append(header)  # first row is data, not a header
    rows.extend(r for r in csv_reader if r)

    if not rows:
        raise ValueError("No student records found in the CSV.")

    success_count = 0
    skipped_count = 0
    limit_reached = False
    limit_reason = ""

    for row in rows:
        if not row:
            continue
        name = str(row[0]).strip()
        if not name:
            skipped_count += 1
            continue

        age: Optional[int] = None
        if len(row) > 1:
            age_str = str(row[1]).strip()
            if age_str.isdigit():
                age = int(age_str)

        allowed, reason = can_add_student(teacher)
        if not allowed:
            limit_reached = True
            limit_reason = reason
            break

        family_code = _generate_family_code()
        sp = StudentProfile(
            name=name,
            age=age,
            batch_id=batch.id,
            family_access_code=family_code,
            account_status="pending",
            institute_id=teacher.primary_institute_id,
        )
        db.session.add(sp)
        success_count += 1

    if not safe_commit():
        db.session.rollback()
        raise RuntimeError("Failed to save bulk onboarding data. Please try again.")

    return success_count, skipped_count, limit_reached, limit_reason


# ---------------------------------------------------------------------------
# Link existing student user by student_code
# ---------------------------------------------------------------------------

def link_student_by_code(
    teacher: User,
    batch: Batch,
    student_code: str,
) -> tuple[bool, str]:
    """
    Link a registered student User to *batch* via their unique student_code.

    Creates a StudentProfile for them if one doesn't already exist.

    Returns:
        (True, success_message) or (False, error_message).
    """
    student_code = student_code.strip().upper()
    if not student_code:
        return False, "Student code is required."

    student_user = User.query.filter_by(
        student_code=student_code, role="student"
    ).first()
    if not student_user:
        return (
            False,
            f"No student found with code '{student_code}'. "
            "Ask the student to share their code from the Student App.",
        )

    display = student_user.display_name or student_user.username

    if student_user.linked_batch_id == batch.id:
        return False, f"'{display}' is already linked to this batch."

    if student_user.linked_batch_id and student_user.linked_batch_id != batch.id:
        return (
            False,
            f"'{display}' is already linked to another batch. "
            "They must unlink from their current batch first.",
        )

    try:
        student_user.linked_teacher_id = teacher.id
        student_user.linked_batch_id = batch.id
        student_user.linked_at = datetime.datetime.now(datetime.UTC)

        sp = StudentProfile.query.filter_by(
            parent_id=student_user.id, batch_id=batch.id
        ).first()
        if not sp:
            safe_name = (
                student_user.display_name
                or (
                    student_user.username.split("@")[0]
                    if student_user.username
                    else "Student"
                )
            )
            family_code = _generate_family_code()
            sp = StudentProfile(
                name=safe_name,
                batch_id=batch.id,
                parent_id=student_user.id,
                family_access_code=family_code,
                account_status="active",
                age=student_user.age,
                institute_id=teacher.primary_institute_id,
            )
            db.session.add(sp)

        if not safe_commit(f"Student '{display}' linked successfully."):
            return False, "Failed to link student. Please try again."

        return True, f"Student '{display}' linked successfully."

    except sqlalchemy.exc.IntegrityError as exc:
        db.session.rollback()
        logger.warning("IntegrityError linking student %s: %s", student_code, exc)
        return False, "That student is already linked. Please refresh and try again."
    except Exception as exc:
        db.session.rollback()
        logger.error("Unexpected error linking student %s: %s", student_code, exc, exc_info=True)
        return False, "An unexpected error occurred. Please try again."


# ---------------------------------------------------------------------------
# Enrollment request approve / reject
# ---------------------------------------------------------------------------

def approve_enrollment(teacher: User, enrollment_id: int) -> tuple[bool, str]:
    """
    Approve a pending Enrollment request owned by *teacher*.

    Returns:
        (True, success_message) or (False, error_message).
    """
    enrollment = db.session.get(Enrollment, enrollment_id)
    if not enrollment:
        return False, "Enrollment request not found."

    from app.services import DataScopingService
    if not DataScopingService.has_resource_access(teacher, CourseClass, enrollment.course.id):
        return False, "Access denied."

    enrollment.status = "approved"
    username = (
        enrollment.student_user.username
        if enrollment.student_user
        else f"id={enrollment_id}"
    )
    if not safe_commit(f"Approved student {username}."):
        return False, "Database error approving enrollment."

    return True, f"Approved student {username}."


def reject_enrollment(teacher: User, enrollment_id: int) -> tuple[bool, str]:
    """
    Reject (delete) a pending Enrollment request owned by *teacher*.

    Returns:
        (True, success_message) or (False, error_message).
    """
    enrollment = db.session.get(Enrollment, enrollment_id)
    if not enrollment:
        return False, "Enrollment request not found."

    from app.services import DataScopingService
    if not DataScopingService.has_resource_access(teacher, CourseClass, enrollment.course.id):
        return False, "Access denied."

    db.session.delete(enrollment)
    if not safe_commit("Rejected student request."):
        return False, "Database error rejecting enrollment."

    return True, "Rejected student request."


# ---------------------------------------------------------------------------
# Remove student from roster
# ---------------------------------------------------------------------------

def remove_student(teacher: User, student_id: int) -> tuple[bool, str]:
    """
    Remove a student from the teacher's roster.

    Tries StudentProfile → Student (legacy) → StudentRoster in order.

    Returns:
        (True, success_message) or (False, error_or_notfound_message).
    """
    # 1. Batch-based profile
    sp = StudentProfile.query.filter_by(id=student_id).first()
    if sp:
        batch = db.session.get(Batch, sp.batch_id)
        from app.services import DataScopingService
        if batch and batch.course_class and DataScopingService.has_resource_access(teacher, CourseClass, batch.course_class_id):
            name = sp.name
            db.session.delete(sp)
            if not safe_commit():
                return False, "Database error while removing student."
            return True, f"Student {name} removed successfully."
        return False, "Access denied."

    # 2. Legacy course-based student
    std = Student.query.filter_by(id=student_id).first()
    if std:
        from app.services import DataScopingService
        if std.course and DataScopingService.has_resource_access(teacher, CourseClass, std.course_id):
            name = std.name
            db.session.delete(std)
            if not safe_commit():
                return False, "Database error while removing student."
            return True, f"Student {name} removed successfully."
        return False, "Access denied."

    # 3. Roster entry
    sr = StudentRoster.query.filter_by(id=student_id, teacher_id=teacher.id).first()
    if sr:
        db.session.delete(sr)
        if not safe_commit():
            return False, "Database error while removing student."
        return True, "Student removed from roster successfully."

    return False, "Student not found or access denied."


# ---------------------------------------------------------------------------
# WhatsApp onboarding — create student profile with known parent
# ---------------------------------------------------------------------------

def create_whatsapp_student_profile(
    batch_id: int,
    student_name: str,
    parent_id: int,
    parent_phone: Optional[str] = None,
) -> tuple[StudentProfile, str]:
    """
    Create a StudentProfile during WhatsApp onboarding, after the parent
    account has been created/resolved.

    Returns:
        (StudentProfile, family_code) on success.

    Raises:
        RuntimeError: DB commit failure.
    """
    family_code = _generate_family_code()
    access_token = secrets.token_urlsafe(24)
    sp = StudentProfile(
        name=student_name,
        batch_id=batch_id,
        parent_id=parent_id,
        parent_phone=parent_phone or None,
        access_token=access_token,
        account_status="active",
        family_access_code=family_code,
    )
    db.session.add(sp)
    # Note: caller must safe_commit() after also completing the state transition.
    return sp, family_code
