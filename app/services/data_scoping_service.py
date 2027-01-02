"""Service to scope database queries based on solo vs multi-tenancy context."""

from app.extensions import db


class DataScopingService:
    @staticmethod
    def institutes_of(user) -> set[int]:
        """Ids of the institutes this user belongs to now."""
        from app.models import Institute, InstituteTeacher
        ids = {user.primary_institute_id, user.institute_admin_of}
        ids.update(r.institute_id for r in db.session.query(InstituteTeacher.institute_id).filter_by(
            user_id=user.id, is_active=True))
        ids.update(r.id for r in db.session.query(Institute.id).filter_by(admin_user_id=user.id))
        return ids - {None}

    @staticmethod
    def teaches(user, course) -> bool:
        """True if this is the user's own class. An institute's class stops
        being theirs when they leave the institute."""
        if course is None or user is None or course.user_id != user.id:
            return False
        return course.institute_id is None or course.institute_id in DataScopingService.institutes_of(user)

    @staticmethod
    def own_courses(user):
        """SQL condition for the same rule as ``teaches``."""
        from app.models import CourseClass
        return db.and_(
            CourseClass.user_id == user.id,
            db.or_(
                CourseClass.institute_id.is_(None),
                CourseClass.institute_id.in_(DataScopingService.institutes_of(user)),
            ),
        )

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
        return CourseClass.query.filter(DataScopingService.own_courses(user))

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
                            db.session.query(CourseClass.id).filter(
                                DataScopingService.own_courses(user)
                            )
                        ),
                    ),
                )
            )
        return Batch.query.join(CourseClass).filter(
            DataScopingService.own_courses(user)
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
                            .filter(DataScopingService.own_courses(user))
                        ),
                    ),
                )
            )
        return (
            StudentProfile.query.join(Batch)
            .join(CourseClass)
            .filter(DataScopingService.own_courses(user))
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
                            db.session.query(CourseClass.id).filter(
                                DataScopingService.own_courses(user)
                            )
                        ),
                    ),
                )
            )
        return FeeLedger.query.join(CourseClass).filter(
            DataScopingService.own_courses(user)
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
                            .filter(DataScopingService.own_courses(user))
                        ),
                    ),
                )
            )
        return (
            Attendance.query.join(StudentProfile)
            .join(Batch)
            .join(CourseClass)
            .filter(DataScopingService.own_courses(user))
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
                            .filter(DataScopingService.own_courses(user))
                        ),
                    ),
                )
            )
        return Exam.query.join(Batch).join(CourseClass).filter(
            DataScopingService.own_courses(user)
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
                            .filter(DataScopingService.own_courses(user))
                        ),
                    ),
                )
            )
        return (
            Score.query.join(StudentProfile)
            .join(Batch)
            .join(CourseClass)
            .filter(DataScopingService.own_courses(user))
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
                            .filter(DataScopingService.own_courses(user))
                        ),
                    ),
                )
            )
        return Homework.query.join(Batch).join(CourseClass).filter(
            DataScopingService.own_courses(user)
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

        # Everything below a class belongs to whoever teaches that class.
        course = DataScopingService._course_of(resource)
        if DataScopingService.teaches(user, course):
            return True

        # Direct user ownership of something that isn't part of a class
        if course is None and hasattr(resource, "user_id") and resource.user_id == user.id:
            return True

        # Someone else in the same institute may look. The class says which
        # institute that is: rows below it can carry an old stamp.
        mine = user.primary_institute_id
        return mine is not None and mine == getattr(course or resource, "institute_id", None)

    @staticmethod
    def runs_institute(user, institute_id) -> bool:
        """True for the owner and the coordinators of this institute."""
        from app.models import Institute, InstituteTeacher
        if institute_id is None:
            return False
        institute = db.session.get(Institute, institute_id)
        if institute is not None and institute.admin_user_id == user.id:
            return True
        return InstituteTeacher.query.filter_by(
            institute_id=institute_id, user_id=user.id, role="coordinator", is_active=True
        ).first() is not None

    @staticmethod
    def can_manage(user, resource_model, resource_id) -> bool:
        """May change or delete this: the class's own teacher, or whoever runs
        the institute. Colleagues only get ``has_resource_access``."""
        if getattr(user, 'role', None) not in ('teacher', 'admin') and not getattr(user, 'is_superadmin', False):
            return False  # somebody who is no longer a teacher
        if not DataScopingService.has_resource_access(user, resource_model, resource_id):
            return False
        if getattr(user, 'role', None) == 'admin' or getattr(user, 'is_superadmin', False):
            return True
        resource = db.session.get(resource_model, resource_id)
        course = DataScopingService._course_of(resource)
        if DataScopingService.teaches(user, course):
            return True
        if course is None and getattr(resource, "user_id", None) == user.id:
            return True
        return DataScopingService.runs_institute(user, getattr(course or resource, "institute_id", None))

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
