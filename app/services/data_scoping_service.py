"""Service to scope database queries based on solo vs multi-tenancy context."""

from app.extensions import db


class DataScopingService:
    @staticmethod
    def scope_courses(user):
        """Scope CourseClass query to user's institute or individual courses."""
        from app.models import CourseClass
        if user.primary_institute_id:
            return CourseClass.query.filter(
                db.or_(
                    CourseClass.institute_id == user.primary_institute_id,
                    db.and_(
                        CourseClass.institute_id.is_(None),
                        CourseClass.user_id == user.id,
                    ),
                )
            )
        return CourseClass.query.filter_by(user_id=user.id)

    @staticmethod
    def scope_batches(user):
        """Scope Batch query to user's institute or individual batches."""
        from app.models import Batch, CourseClass
        if user.primary_institute_id:
            return Batch.query.filter(
                db.or_(
                    Batch.institute_id == user.primary_institute_id,
                    db.and_(
                        Batch.institute_id.is_(None),
                        Batch.course_class_id.in_(
                            db.session.query(CourseClass.id).filter_by(
                                user_id=user.id
                            )
                        ),
                    ),
                )
            )
        return Batch.query.join(CourseClass).filter(
            CourseClass.user_id == user.id
        )

    @staticmethod
    def scope_students(user):
        """Scope StudentProfile query to user's institute or individual students."""
        from app.models import StudentProfile, Batch, CourseClass
        if user.primary_institute_id:
            return StudentProfile.query.filter(
                db.or_(
                    StudentProfile.institute_id == user.primary_institute_id,
                    db.and_(
                        StudentProfile.institute_id.is_(None),
                        StudentProfile.batch_id.in_(
                            db.session.query(Batch.id)
                            .join(CourseClass)
                            .filter(CourseClass.user_id == user.id)
                        ),
                    ),
                )
            )
        return (
            StudentProfile.query.join(Batch)
            .join(CourseClass)
            .filter(CourseClass.user_id == user.id)
        )

    @staticmethod
    def scope_finance(user):
        """Scope FeeLedger query to user's institute or individual finance records."""
        from app.models import FeeLedger, CourseClass
        if user.primary_institute_id:
            return FeeLedger.query.filter(
                db.or_(
                    FeeLedger.institute_id == user.primary_institute_id,
                    db.and_(
                        FeeLedger.institute_id.is_(None),
                        FeeLedger.class_id.in_(
                            db.session.query(CourseClass.id).filter_by(
                                user_id=user.id
                            )
                        ),
                    ),
                )
            )
        return FeeLedger.query.join(CourseClass).filter(
            CourseClass.user_id == user.id
        )

    @staticmethod
    def scope_attendance(user):
        """Scope Attendance query to user's institute or individual attendance records."""
        from app.models import Attendance, StudentProfile, Batch, CourseClass
        if user.primary_institute_id:
            return Attendance.query.filter(
                db.or_(
                    Attendance.institute_id == user.primary_institute_id,
                    db.and_(
                        Attendance.institute_id.is_(None),
                        Attendance.student_id.in_(
                            db.session.query(StudentProfile.id)
                            .join(Batch)
                            .join(CourseClass)
                            .filter(CourseClass.user_id == user.id)
                        ),
                    ),
                )
            )
        return (
            Attendance.query.join(StudentProfile)
            .join(Batch)
            .join(CourseClass)
            .filter(CourseClass.user_id == user.id)
        )

    @staticmethod
    def scope_exams(user):
        """Scope Exam query to user's institute or individual exams."""
        from app.models import Exam, Batch, CourseClass
        if user.primary_institute_id:
            return Exam.query.filter(
                db.or_(
                    Exam.institute_id == user.primary_institute_id,
                    db.and_(
                        Exam.institute_id.is_(None),
                        Exam.batch_id.in_(
                            db.session.query(Batch.id)
                            .join(CourseClass)
                            .filter(CourseClass.user_id == user.id)
                        ),
                    ),
                )
            )
        return Exam.query.join(Batch).join(CourseClass).filter(
            CourseClass.user_id == user.id
        )

    @staticmethod
    def scope_scores(user):
        """Scope Score query to user's institute or individual scores."""
        from app.models import Score, StudentProfile, Batch, CourseClass
        if user.primary_institute_id:
            return Score.query.filter(
                db.or_(
                    Score.institute_id == user.primary_institute_id,
                    db.and_(
                        Score.institute_id.is_(None),
                        Score.student_id.in_(
                            db.session.query(StudentProfile.id)
                            .join(Batch)
                            .join(CourseClass)
                            .filter(CourseClass.user_id == user.id)
                        ),
                    ),
                )
            )
        return (
            Score.query.join(StudentProfile)
            .join(Batch)
            .join(CourseClass)
            .filter(CourseClass.user_id == user.id)
        )

    @staticmethod
    def scope_homeworks(user):
        """Scope Homework query to user's institute or individual homeworks."""
        from app.models import Homework, Batch, CourseClass
        if user.primary_institute_id:
            return Homework.query.filter(
                db.or_(
                    Homework.institute_id == user.primary_institute_id,
                    db.and_(
                        Homework.institute_id.is_(None),
                        Homework.batch_id.in_(
                            db.session.query(Batch.id)
                            .join(CourseClass)
                            .filter(CourseClass.user_id == user.id)
                        ),
                    ),
                )
            )
        return Homework.query.join(Batch).join(CourseClass).filter(
            CourseClass.user_id == user.id
        )

    @staticmethod
    def has_resource_access(user, resource_model, resource_id) -> bool:
        """Check if user has access to a specific database resource."""
        if not user or not user.is_authenticated:
            return False

        if getattr(user, 'role', None) == 'admin' or getattr(user, 'is_superadmin', False):
            return True

        resource = db.session.get(resource_model, resource_id)
        if not resource:
            return False

        # Direct user ownership
        if hasattr(resource, "user_id") and resource.user_id == user.id:
            return True

        # Everything below a class belongs to whoever teaches that class.
        course = DataScopingService._course_of(resource)
        if course is not None and course.user_id == user.id:
            return True

        # Someone else in the same institute. Some older rows have no
        # institute_id of their own, so the class's counts too.
        mine = user.primary_institute_id
        return mine is not None and mine in (
            getattr(resource, "institute_id", None),
            getattr(course, "institute_id", None),
        )

    @staticmethod
    def _course_of(resource):
        """The CourseClass this row belongs to, or None."""
        from app.models import (
            Attendance, Batch, CourseClass, Exam, FeeLedger, Homework, Score, StudentProfile,
        )
        if isinstance(resource, CourseClass):
            return resource
        if isinstance(resource, FeeLedger):
            return resource.course
        if isinstance(resource, (Score, Attendance)):
            resource = db.session.get(StudentProfile, resource.student_id)
        if isinstance(resource, (StudentProfile, Exam, Homework)):
            resource = resource.batch
        return resource.course_class if isinstance(resource, Batch) else None

    @staticmethod
    def is_family_of_course(user, course) -> bool:
        """True for a student who is in this class, or the parent of one."""
        from app.models import Batch, Enrollment, StudentProfile
        if not user or not user.is_authenticated or course is None:
            return False
        batch_ids = [r.id for r in db.session.query(Batch.id).filter_by(course_class_id=course.id)]
        if user.role == "student":
            if user.linked_batch_id and user.linked_batch_id in batch_ids:
                return True
            if Enrollment.query.filter_by(
                student_id=user.id, class_id=course.id, status="approved"
            ).first():
                return True
        if user.role not in ("student", "parent") or not batch_ids:
            return False
        return StudentProfile.query.filter(
            StudentProfile.batch_id.in_(batch_ids),
            db.or_(
                StudentProfile.parent_id == user.id,
                StudentProfile.student_user_id == user.id,
            ),
        ).first() is not None
