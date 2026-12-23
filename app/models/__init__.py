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
from .user import AuditLog, ConsentAuditLog, Plan, TeacherCode, User

__all__ = [
    "db",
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
