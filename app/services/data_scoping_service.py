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
        resource = db.session.get(resource_model, resource_id)
        if not resource:
            return False

        # If scoped to institute, check institute matching
        if hasattr(resource, "institute_id") and resource.institute_id is not None:
            return resource.institute_id == user.primary_institute_id

        # Otherwise check ownership
        if hasattr(resource, "user_id"):
            return resource.user_id == user.id

        # Fallback relationship traversal
        model_name = resource_model.__name__
        if model_name == "Batch":
            return resource.course_class.user_id == user.id
        elif model_name == "StudentProfile":
            return resource.batch.course_class.user_id == user.id
        elif model_name in ("Exam", "Homework"):
            return resource.batch.course_class.user_id == user.id
        elif model_name == "Score":
            return resource.student.batch.course_class.user_id == user.id
        elif model_name == "Attendance":
            return resource.student.batch.course_class.user_id == user.id
        elif model_name == "FeeLedger":
            return resource.course.user_id == user.id

        return False
