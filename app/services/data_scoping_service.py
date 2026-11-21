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

        # Course/Batch relationship ownership traversal
        model_name = getattr(resource_model, '__name__', '')
        try:
            if model_name == "Batch" and resource.course_class and resource.course_class.user_id == user.id:
                return True
            elif model_name == "StudentProfile" and resource.batch and resource.batch.course_class and resource.batch.course_class.user_id == user.id:
                return True
            elif model_name in ("Exam", "Homework") and resource.batch and resource.batch.course_class and resource.batch.course_class.user_id == user.id:
                return True
            elif model_name == "Score" and resource.student and resource.student.batch and resource.student.batch.course_class and resource.student.batch.course_class.user_id == user.id:
                return True
            elif model_name == "Attendance" and resource.student and resource.student.batch and resource.student.batch.course_class and resource.student.batch.course_class.user_id == user.id:
                return True
            elif model_name == "FeeLedger" and resource.course and resource.course.user_id == user.id:
                return True
        except Exception:
            pass

        # Institute-scoped access fallback
        if (
            hasattr(resource, "institute_id")
            and resource.institute_id is not None
            and user.primary_institute_id is not None
            and resource.institute_id == user.primary_institute_id
        ):
            return True

        return False
