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
)
from .attendance import Attendance, ClassSession
from .course import Batch, ClassSchedule, CourseClass, DashboardBatch, Enrollment
from .curriculum import CurriculumMaster, MasterSyllabus, SyllabusTopic, Topic
from .finance import FeeLedger
from .misc import MigrationLog, StudyResource, SupportTicket, study_resource_assignments, ParentInteraction
from .student import Badge, Student, StudentBadge, StudentPost, StudentProfile, StudentRoster
from .user import Plan, TeacherCode, User

__all__ = [
    "db",
    # user
    "User",
    "TeacherCode",
    "Plan",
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
]
