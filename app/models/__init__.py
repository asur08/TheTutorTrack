"""All models re-exported for convenient imports.

Usage:
    from app.models import User, CourseClass, db
    from app.models.user import User  # also valid
"""

from app.extensions import db

from .assessment import (
    Exam,
    ExamSection,
    Homework,
    HomeworkStatus,
    Quiz,
    QuizAttempt,
    Score,
    TestRecord,
    TestScore,
    AIGeneratedSet,
    GeneratedQuestion,
)
from .attendance import Attendance, ClassSession
from .course import Batch, ClassSchedule, CourseClass, DashboardBatch, Enrollment
from .curriculum import CurriculumMaster, MasterSyllabus, SyllabusTopic, Topic
from .finance import FeeLedger
from .misc import BackgroundJob, MigrationLog, StudyResource, SupportTicket, study_resource_assignments, ParentInteraction
from .student import Badge, Student, StudentBadge, StudentPost, StudentProfile, StudentRoster
from .institute import Institute, InstituteTeacher, InstituteInvitation, InstituteJoinRequest
from .referral import TeacherReferral
from .quest import AvatarProfile, Entitlement, PassRequest, PracticeAttempt, StudentItem, TeacherPick, XpLedger
from .user import AuditLog, ConsentAuditLog, Plan, TeacherCode, User

__all__ = [
    "db",
    "AvatarProfile", "Entitlement", "PassRequest", "PracticeAttempt", "StudentItem", "TeacherPick", "XpLedger",
    "TeacherReferral",
    # institute
    "Institute",
    "InstituteTeacher",
    "InstituteInvitation",
    "InstituteJoinRequest",
    # user
    "User",
    "TeacherCode",
    "Plan",
    "ConsentAuditLog",
    # course
    "CourseClass",
    "Enrollment",
    "Batch",
    "ClassSchedule",
    "DashboardBatch",
    # student
    "Student",
    "StudentProfile",
    "StudentRoster",
    "StudentPost",
    "Badge",
    "StudentBadge",
    # curriculum
    "MasterSyllabus",
    "Topic",
    "SyllabusTopic",
    "CurriculumMaster",
    # assessment
    "TestRecord",
    "TestScore",
    "Exam",
    "ExamSection",
    "Score",
    "Quiz",
    "QuizAttempt",
    "Homework",
    "HomeworkStatus",
    "AIGeneratedSet",
    "GeneratedQuestion",
    # attendance
    "ClassSession",
    "Attendance",
    # finance
    "FeeLedger",
    # misc
    "SupportTicket",
    "MigrationLog",
    "StudyResource",
    "study_resource_assignments",
    "ParentInteraction",
    "AuditLog",
    "BackgroundJob",
]


# F7: keep the stored last-10-digit phone numbers in step.
from ._phone import keep_in_step as _keep_in_step  # noqa: E402

_keep_in_step(User, "phone_number", "phone_last10")
_keep_in_step(StudentProfile, "parent_phone", "parent_phone_last10")
_keep_in_step(Student, "parent_phone", "parent_phone_last10")
