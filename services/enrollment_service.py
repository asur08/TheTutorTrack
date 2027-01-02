"""
Enrollment Service — single source of truth for all student enrollment operations.

Previously duplicated across:
  - blueprints/teacher/        (add_student, add_student_to_batch, bulk_onboard,
                                 link_student_by_code, approve_request, reject_request,
                                 deleting students, batches and classes)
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
    Homework,
    HomeworkStatus,
    Student,
    StudentProfile,
    User,
    _generate_family_code,
    db,
)
from app.helpers import normalise_phone, safe_commit
from app.plan_limits import can_add_student
from app.utils import ist_today

logger = logging.getLogger(__name__)


def _resolve_parent_user_id(parent_phone: Optional[str]) -> Optional[int]:
    """Find the existing User whose *verified* phone is exactly parent_phone.

    SEC-C2: this used to be a "contains" match on phone OR email, so a teacher
    could type a few digits and link a student to any account (then log in as
    it with the student's Family Access Code). Now: the full number with its
    country code, verified phones only, never email.
    """
    from app.helpers import phone_holders
    for user in phone_holders(parent_phone):
        if user.phone_verified:
            return user.id
    return None


# ---------------------------------------------------------------------------
# One student list
# ---------------------------------------------------------------------------
# ``student_profiles`` is the student list. The older ``students`` table is
# only looked at here, to copy across children who were never moved. The two
# tables have overlapping ids, so an id in a URL always means a profile id.

def _name_key(name: Optional[str]) -> str:
    """'  Rohan  IYER' and 'rohan iyer' are the same child."""
    return " ".join((name or "").split()).casefold()


def ensure_profiles(courses) -> int:
    """Give every child in the old table a StudentProfile. Returns how many
    were added.

    Takes one course or a list. Matches on class + name, so running it again
    adds nothing. When there is nothing to do it costs one or two small
    queries. The old rows are left alone.
    """
    if isinstance(courses, CourseClass):
        courses = [courses]
    by_id = {c.id: c for c in courses if c is not None and c.id is not None}
    if not by_id:
        return 0

    legacy = (
        db.session.query(Student.course_id, Student.name, Student.parent_phone)
        .filter(Student.course_id.in_(list(by_id)))
        .order_by(Student.id)
        .all()
    )
    if not legacy:
        return 0

    def missing_rows():
        have = {
            (course_id, _name_key(name))
            for course_id, name in db.session.query(
                Batch.course_class_id, StudentProfile.name
            ).join(StudentProfile, StudentProfile.batch_id == Batch.id)
            .filter(Batch.course_class_id.in_(list(by_id)))
        }
        rows = []
        for row in legacy:
            key = (row.course_id, _name_key(row.name))
            if key[1] and key not in have:
                have.add(key)
                rows.append(row)
        return rows

    missing = missing_rows()
    if not missing:
        return 0

    # Two page loads at the same moment must not both add the child: lock the
    # classes (Postgres), then look again.
    db.session.query(CourseClass.id).filter(
        CourseClass.id.in_({r.course_id for r in missing})
    ).order_by(CourseClass.id).with_for_update().all()
    missing = missing_rows()

    added = []
    for row in missing:
        batch = first_batch(by_id[row.course_id])
        profile = StudentProfile(
            name=" ".join(row.name.split()),
            batch_id=batch.id,
            parent_phone=row.parent_phone or None,
            access_token=secrets.token_urlsafe(24),
            family_access_code=_generate_family_code(),
            account_status="pending",
            institute_id=batch.institute_id or by_id[row.course_id].institute_id,
        )
        db.session.add(profile)
        added.append(profile)
    db.session.flush()
    for profile in added:
        add_open_homework(profile)
    if not safe_commit():
        return 0
    # Lists loaded before this call are out of date.
    for course in by_id.values():
        db.session.expire(course, ["batches"])
        for batch in course.batches:
            db.session.expire(batch, ["students"])
    return len(added)


def first_batch(course: CourseClass) -> Batch:
    """The class's oldest batch, made if there is none (caller commits)."""
    batch = (
        Batch.query.filter_by(course_class_id=course.id).order_by(Batch.id).first()
    )
    if batch is None:
        batch = Batch(
            name="Main Batch",
            course_class_id=course.id,
            institute_id=course.institute_id,
        )
        db.session.add(batch)
        db.session.flush()
    return batch


def add_open_homework(profile: StudentProfile) -> None:
    """A child who joins late gets the homework that is still to be handed in
    (caller commits; ``profile`` must be flushed)."""
    open_ids = [
        row.id for row in db.session.query(Homework.id).filter(
            Homework.batch_id == profile.batch_id,
            Homework.due_date >= ist_today(),
        )
    ]
    if not open_ids:
        return
    have = {
        row.homework_id for row in db.session.query(HomeworkStatus.homework_id).filter(
            HomeworkStatus.student_id == profile.id,
            HomeworkStatus.homework_id.in_(open_ids),
        )
    }
    for homework_id in open_ids:
        if homework_id not in have:
            db.session.add(HomeworkStatus(homework_id=homework_id, student_id=profile.id))


def find_in_batch(batch: Batch, name: str) -> Optional[StudentProfile]:
    """The child with this name in this batch, whatever the capitals."""
    key = _name_key(name)
    for profile in StudentProfile.query.filter_by(batch_id=batch.id):
        if _name_key(profile.name) == key:
            return profile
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

    if len(name) > 150:
        raise ValueError("That name is too long.")

    if parent_phone and not normalise_phone(parent_phone):
        raise ValueError("That phone number does not look right. Please type all 10 digits.")

    if find_in_batch(batch, name):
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
        institute_id=batch.course_class.institute_id,
    )
    db.session.add(sp)
    db.session.flush()
    add_open_homework(sp)

    if not safe_commit():
        raise ValueError("We could not save this student. Please try again.")

    return sp, family_code


# ---------------------------------------------------------------------------
# Course-based enrollment (no batch picked)
# ---------------------------------------------------------------------------

def enroll_student_to_course(
    teacher: User,
    course: CourseClass,
    name: str,
    roll_number: str = "",
    parent_phone: str = "",
) -> tuple[StudentProfile, str]:
    """
    Add a student to *course* when no batch was picked. They go into the
    class's first batch.

    Returns:
        (StudentProfile, family_code) on success.

    Raises:
        ValueError: plan limit hit, duplicate name, or DB commit failure.
    """
    ensure_profiles(course)
    name = (name or "").strip()
    key = _name_key(name)
    if key and any(
        _name_key(row.name) == key
        for row in db.session.query(StudentProfile.name)
        .join(Batch, StudentProfile.batch_id == Batch.id)
        .filter(Batch.course_class_id == course.id)
    ):
        raise ValueError(f'Student "{name}" is already enrolled in this class.')

    # Checked here as well so a refused student leaves no empty batch behind.
    allowed, reason = can_add_student(teacher)
    if not allowed:
        raise ValueError(reason)

    profile, family_code = enroll_student_to_batch(
        teacher, first_batch(course), name, parent_phone=parent_phone or None
    )
    # A typed roll number only has a home in the old table, so that is the one
    # case that still writes there.
    if (roll_number or "").strip():
        db.session.add(Student(
            name=name,
            roll_number=roll_number.strip()[:50],
            parent_phone=parent_phone or None,
            course_id=course.id,
        ))
        safe_commit()
    return profile, family_code


# ---------------------------------------------------------------------------
# Bulk CSV enrollment
# ---------------------------------------------------------------------------

MAX_CSV_ROWS = 1000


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
    for row in csv_reader:
        if row:
            rows.append(row)
        if len(rows) > MAX_CSV_ROWS:
            raise ValueError(f"Please upload at most {MAX_CSV_ROWS} students at a time.")

    if not rows:
        raise ValueError("No student records found in the CSV.")

    success_count = 0
    skipped_count = 0
    added: list[StudentProfile] = []
    # Uploading the same file twice must not add everyone twice.
    seen = {
        _name_key(row.name)
        for row in db.session.query(StudentProfile.name).filter_by(batch_id=batch.id)
    }
    limit_reached = False
    limit_reason = ""

    for row in rows:
        if not row:
            continue
        name = str(row[0]).strip()
        if not name or len(name) > 150 or _name_key(name) in seen:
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
            institute_id=batch.course_class.institute_id,
        )
        db.session.add(sp)
        added.append(sp)
        seen.add(_name_key(name))
        success_count += 1

    db.session.flush()
    for sp in added:
        add_open_homework(sp)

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

    allowed, reason = can_add_student(teacher)
    if not allowed:
        return False, reason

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
                student_user_id=student_user.id,
                family_access_code=family_code,
                account_status="active",
                age=student_user.age,
                institute_id=batch.course_class.institute_id,
            )
            db.session.add(sp)
            db.session.flush()
            add_open_homework(sp)

        if not safe_commit():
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
    if not DataScopingService.can_manage(teacher, CourseClass, enrollment.course.id):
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
    if not DataScopingService.can_manage(teacher, CourseClass, enrollment.course.id):
        return False, "Access denied."

    db.session.delete(enrollment)
    if not safe_commit("Rejected student request."):
        return False, "Database error rejecting enrollment."

    return True, "Rejected student request."


# ---------------------------------------------------------------------------
# Remove students, batches and classes
# ---------------------------------------------------------------------------
# Postgres refuses to delete a row other rows still point at, so everything
# that points at a child is removed first, by name. Bulk deletes skip the ORM
# cascades, hence the expire_all() at the end.

class FeesNeedConfirm(Exception):
    """The student has confirmed payments and nobody agreed to erase them."""

    def __init__(self, name: str, count: int, amount: int):
        self.name, self.count, self.amount = name, count, amount
        payments = "1 fee payment" if count == 1 else f"{count} fee payments"
        super().__init__(
            f"{name} was not deleted. {payments} (₹{amount:,}) are saved for this "
            "student and would be erased too."
        )


def confirmed_fees(profile_id: int) -> tuple[int, int]:
    """(how many, total rupees) of the payments that deleting would erase."""
    from app.models import FeeLedger
    count, amount = db.session.query(
        db.func.count(FeeLedger.id), db.func.coalesce(db.func.sum(FeeLedger.amount_due), 0)
    ).filter(
        FeeLedger.student_profile_id == profile_id, FeeLedger.status == "confirmed"
    ).one()
    return int(count), int(amount)


def fees_block(condition) -> Optional[str]:
    """Why a batch or class should not be deleted yet, or None.

    ``condition`` picks the batches or the class. Payment history is money
    evidence, so erasing it takes a separate yes (``confirm_fees=1``).
    """
    from app.models import FeeLedger
    count, amount = db.session.query(
        db.func.count(db.distinct(FeeLedger.id)), db.func.coalesce(db.func.sum(FeeLedger.amount_due), 0)
    ).select_from(FeeLedger).join(
        StudentProfile, StudentProfile.id == FeeLedger.student_profile_id
    ).join(Batch, Batch.id == StudentProfile.batch_id).join(
        CourseClass, CourseClass.id == Batch.course_class_id
    ).filter(FeeLedger.status == "confirmed", condition).one()
    if not count:
        return None
    payments = "1 fee payment" if count == 1 else f"{count} fee payments"
    return (f"Nothing was deleted. {payments} (₹{int(amount):,}) would be erased too. "
            'If you are sure, tick "Also delete the payment history" and try again.')


def _delete(model, condition) -> None:
    model.query.filter(condition).delete(synchronize_session=False)


def _delete_profiles(profile_ids: list[int]) -> None:
    """Delete these profiles and everything recorded about them."""
    from app.models import (
        Attendance, FeeLedger, ParentInteraction, QuizAttempt, Score, StudentBadge,
    )
    from app.models.quest import (
        AvatarProfile, Entitlement, PassRequest, PracticeAttempt, StudentItem, TeacherPick, XpLedger,
    )
    from app.models.student import WhatsAppParentChatState
    if not profile_ids:
        return
    rows = StudentProfile.query.filter(StudentProfile.id.in_(profile_ids)).all()
    course_of = dict(
        db.session.query(Batch.id, Batch.course_class_id)
        .filter(Batch.id.in_({p.batch_id for p in rows})).all()
    )
    keys = {(course_of.get(p.batch_id), _name_key(p.name)) for p in rows}
    links = [(p.batch_id, i) for p in rows for i in (p.student_user_id, p.parent_id) if i]

    accounts = {(course_of.get(batch_id), user_id) for batch_id, user_id in links}

    db.session.flush()
    for model, column in (
        (Score, Score.student_id),
        (Attendance, Attendance.student_id),
        (HomeworkStatus, HomeworkStatus.student_id),
        (QuizAttempt, QuizAttempt.student_id),
        (StudentBadge, StudentBadge.student_profile_id),
        (ParentInteraction, ParentInteraction.student_id),
        (FeeLedger, FeeLedger.student_profile_id),
        *((model, model.student_profile_id) for model in (
            AvatarProfile, Entitlement, PassRequest, PracticeAttempt, StudentItem, TeacherPick, XpLedger)),
    ):
        _delete(model, column.in_(profile_ids))
    WhatsAppParentChatState.query.filter(
        WhatsAppParentChatState.active_student_id.in_(profile_ids)
    ).update({"active_student_id": None, "state": "IDLE"}, synchronize_session=False)
    # A student's own account can be linked to a batch again later.
    for batch_id, user_id in links:
        User.query.filter_by(id=user_id, role="student", linked_batch_id=batch_id).update(
            {"linked_batch_id": None, "linked_teacher_id": None, "linked_at": None},
            synchronize_session=False,
        )
    _delete(StudentProfile, StudentProfile.id.in_(profile_ids))
    _end_enrollments({(course_id, user_id) for course_id, user_id in accounts if course_id})
    _delete_old_rows(keys)
    from app.services.file_service import delete_student_reports
    delete_student_reports(profile_ids)


def _end_enrollments(accounts: set) -> None:
    """An approved enrollment opens the class by itself, so it goes with the
    child, unless the account still has another child in that class."""
    for course_id, user_id in accounts:
        still_there = (
            db.session.query(StudentProfile.id)
            .join(Batch, StudentProfile.batch_id == Batch.id)
            .filter(Batch.course_class_id == course_id,
                    db.or_(StudentProfile.student_user_id == user_id, StudentProfile.parent_id == user_id))
            .first()
        )
        if not still_there:
            _delete(Enrollment, db.and_(Enrollment.class_id == course_id, Enrollment.student_id == user_id))


def _delete_old_rows(keys: set) -> None:
    """Drop the matching rows in the old table, or ensure_profiles would bring
    the child back. Kept while another profile in the class has that name."""
    from app.models import TestRecord
    course_ids = {c for c, _ in keys if c}
    if not course_ids:
        return
    still = {
        (course_id, _name_key(name)) for course_id, name in
        db.session.query(Batch.course_class_id, StudentProfile.name)
        .join(StudentProfile, StudentProfile.batch_id == Batch.id)
        .filter(Batch.course_class_id.in_(course_ids))
    }
    old_ids = [
        row.id for row in db.session.query(Student.id, Student.course_id, Student.name)
        .filter(Student.course_id.in_(course_ids))
        if (row.course_id, _name_key(row.name)) in keys - still
    ]
    if old_ids:
        _delete(TestRecord, TestRecord.student_id.in_(old_ids))
        _delete(Student, Student.id.in_(old_ids))


def remove_student(teacher: User, student_id: int, confirm_fees: bool = False) -> tuple[bool, str]:
    """
    Delete the one StudentProfile with this id, if *teacher* may.

    Returns:
        (True, success_message) or (False, error_or_notfound_message).

    Raises:
        FeesNeedConfirm: confirmed payments exist and ``confirm_fees`` is off.
    """
    from app.services import DataScopingService
    sp = db.session.get(StudentProfile, student_id)
    if sp is None:
        return False, "Student not found."
    batch = db.session.get(Batch, sp.batch_id)
    if not batch or not DataScopingService.can_manage(
        teacher, CourseClass, batch.course_class_id
    ):
        return False, "Access denied."

    name = sp.name
    count, amount = confirmed_fees(sp.id)
    if count and not confirm_fees:
        raise FeesNeedConfirm(name, count, amount)

    try:
        _delete_profiles([sp.id])
        db.session.commit()
    except Exception:
        db.session.rollback()
        logger.exception("Could not delete student %s", student_id)
        return False, "We could not delete this student. Please try again."
    db.session.expire_all()
    return True, f"{name} was deleted."


def _delete_batches(batch_ids: list[int]) -> None:
    from app.models import (
        AIGeneratedSet, Attendance, ClassSchedule, ClassSession, Exam, ExamSection,
        Score, StudentPost,
    )
    from app.models.student import WhatsAppOnboardingState
    if not batch_ids:
        return

    def ids(model):
        return [r.id for r in db.session.query(model.id).filter(model.batch_id.in_(batch_ids))]

    _delete_profiles(ids(StudentProfile))
    _delete(Attendance, Attendance.session_id.in_(ids(ClassSession)))
    _delete(ClassSession, ClassSession.batch_id.in_(batch_ids))
    exam_ids = ids(Exam)
    _delete(Score, Score.exam_id.in_(exam_ids))
    _delete(ExamSection, ExamSection.exam_id.in_(exam_ids))
    _delete(Exam, Exam.id.in_(exam_ids))
    _delete(HomeworkStatus, HomeworkStatus.homework_id.in_(ids(Homework)))
    for model in (Homework, ClassSchedule, StudentPost, WhatsAppOnboardingState):
        _delete(model, model.batch_id.in_(batch_ids))
    AIGeneratedSet.query.filter(AIGeneratedSet.batch_id.in_(batch_ids)).update(
        {"batch_id": None}, synchronize_session=False)
    User.query.filter(User.linked_batch_id.in_(batch_ids)).update(
        {"linked_batch_id": None, "linked_teacher_id": None, "linked_at": None},
        synchronize_session=False,
    )
    _delete(Batch, Batch.id.in_(batch_ids))


def delete_batch(batch_id: int) -> bool:
    """Delete a batch and everything in it. The caller checks access."""
    try:
        _delete_batches([batch_id])
        db.session.commit()
    except Exception:
        db.session.rollback()
        logger.exception("Could not delete batch %s", batch_id)
        return False
    db.session.expire_all()
    return True


def delete_course(course_id: int) -> bool:
    """Delete a class with its batches and topics. The caller checks access.

    Study files shared with another class stay there.
    """
    from app.models import Quiz, QuizAttempt, StudyResource, TestRecord, Topic
    try:
        _delete_batches([
            r.id for r in db.session.query(Batch.id).filter_by(course_class_id=course_id)
        ])
        for res in StudyResource.query.filter_by(course_id=course_id).all():
            other = next((c for c in res.assigned_courses if c.id != course_id), None)
            if other is not None:
                res.course_id = other.id
        topic_ids = [r.id for r in db.session.query(Topic.id).filter_by(course_id=course_id)]
        quiz_ids = [r.id for r in db.session.query(Quiz.id).filter(Quiz.topic_id.in_(topic_ids))]
        _delete(QuizAttempt, QuizAttempt.quiz_id.in_(quiz_ids))
        _delete(Quiz, Quiz.id.in_(quiz_ids))
        old_ids = [r.id for r in db.session.query(Student.id).filter_by(course_id=course_id)]
        _delete(TestRecord, TestRecord.student_id.in_(old_ids))
        _delete(Student, Student.id.in_(old_ids))
        db.session.flush()
        db.session.expire_all()
        # Topics, join requests, fees and files go with the class (ORM cascades).
        db.session.delete(db.session.get(CourseClass, course_id))
        db.session.commit()
    except Exception:
        db.session.rollback()
        logger.exception("Could not delete class %s", course_id)
        return False
    db.session.expire_all()
    return True


# ---------------------------------------------------------------------------
# WhatsApp onboarding — create student profile with known parent
# ---------------------------------------------------------------------------

def create_whatsapp_student_profile(
    batch_id: int,
    student_name: str,
    parent_id: Optional[int],
    parent_phone: Optional[str] = None,
) -> tuple[StudentProfile, str]:
    """
    Create a StudentProfile during WhatsApp onboarding. ``parent_id`` is None
    until the parent confirms their email address.

    Returns:
        (StudentProfile, family_code) on success.

    Raises:
        RuntimeError: DB commit failure.
    """
    batch = db.session.get(Batch, batch_id)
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
        institute_id=batch.institute_id if batch else None,
    )
    db.session.add(sp)
    db.session.flush()
    add_open_homework(sp)
    # Note: caller must safe_commit() after also completing the state transition.
    return sp, family_code
