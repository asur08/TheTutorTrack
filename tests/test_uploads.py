"""Tests for the authenticated file-serving blueprint (blueprints/uploads.py).

Covers access control for homework and study_materials categories:
- Authentication requirement
- Category whitelisting
- File-on-disk existence checks
- Superadmin bypass
- Teacher ownership checks
- Student enrollment checks
"""

import datetime
import os

import pytest
from werkzeug.security import generate_password_hash


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_user(db, *, username, role="student", is_superadmin=False):
    """Create a verified, approved user and flush to get an id."""
    from app import User

    user = User(
        username=username,
        password_hash=generate_password_hash("testpass"),
        role=role,
        is_verified=True,
        is_approved=True,
        is_superadmin=is_superadmin,
    )
    db.session.add(user)
    db.session.flush()
    return user


def _make_course(db, *, teacher):
    """Create a CourseClass owned by *teacher*."""
    from app import CourseClass

    course = CourseClass(
        user_id=teacher.id,
        grade_level=10,
        subject="Mathematics",
    )
    db.session.add(course)
    db.session.flush()
    return course


def _make_batch(db, *, course):
    """Create a Batch linked to *course*."""
    from app import Batch

    batch = Batch(name="Batch A", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()
    return batch


def _make_enrollment(db, *, student, course):
    """Enroll *student* in *course*."""
    from app import Enrollment

    enrollment = Enrollment(
        student_id=student.id,
        class_id=course.id,
        status="approved",
    )
    db.session.add(enrollment)
    db.session.flush()
    return enrollment


def _make_homework(db, *, batch, filename):
    """Create a Homework record whose resource_url contains *filename*."""
    from app import Homework

    hw = Homework(
        batch_id=batch.id,
        title="HW 1",
        due_date=datetime.date(2026, 6, 1),
        resource_url=f"/uploads/homework/{filename}",
    )
    db.session.add(hw)
    db.session.flush()
    return hw


def _make_study_resource(db, *, course, filename):
    """Create a StudyResource whose file_path contains *filename*."""
    from app import StudyResource

    res = StudyResource(
        course_id=course.id,
        title="Chapter 1 Notes",
        file_path=f"/uploads/study_materials/{filename}",
    )
    db.session.add(res)
    db.session.flush()
    return res


def _login(client, user):
    """Log *user* into the Flask test client session."""
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)


def _create_file(app, category, filename, content=b"dummy"):
    """Create a real file under the configured UPLOAD_FOLDER/<category>/."""
    upload_root = app.config["UPLOAD_FOLDER"]
    directory = os.path.join(upload_root, category)
    os.makedirs(directory, exist_ok=True)
    filepath = os.path.join(directory, filename)
    with open(filepath, "wb") as fh:
        fh.write(content)
    return filepath


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def upload_app(app, tmp_path):
    """Yields the Flask app with UPLOAD_FOLDER pointed at a temp directory."""
    app.config["UPLOAD_FOLDER"] = str(tmp_path / "uploads")
    yield app


@pytest.fixture()
def uclient(upload_app):
    """Test client bound to the upload-aware app."""
    return upload_app.test_client()


# ---------------------------------------------------------------------------
# 1. Authentication
# ---------------------------------------------------------------------------

class TestAuthRequired:
    def test_serve_upload_requires_login(self, uclient):
        """Unauthenticated GET should redirect to the login page."""
        resp = uclient.get("/uploads/homework/somefile.pdf")
        assert resp.status_code in (301, 302)
        assert "login" in resp.headers["Location"].lower()


# ---------------------------------------------------------------------------
# 2. Category validation
# ---------------------------------------------------------------------------

class TestCategoryValidation:
    def test_disallowed_category_returns_404(self, upload_app, uclient, db):
        """A category not in {'homework', 'study_materials'} yields 404."""
        teacher = _make_user(db, username="t_cat", role="teacher")
        db.session.commit()
        _login(uclient, teacher)

        resp = uclient.get("/uploads/exams/somefile.pdf")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# 3. File existence
# ---------------------------------------------------------------------------

class TestFileExistence:
    def test_file_not_on_disk_returns_404(self, upload_app, uclient, db):
        """Valid category but the file does not exist on disk yields 404."""
        teacher = _make_user(db, username="t_nofile", role="teacher")
        db.session.commit()
        _login(uclient, teacher)

        resp = uclient.get("/uploads/homework/nonexistent.pdf")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# 4. Superadmin bypass
# ---------------------------------------------------------------------------

class TestSuperadminAccess:
    def test_superadmin_can_access_any_file(self, upload_app, uclient, db):
        """A superadmin bypasses ownership and enrollment checks."""
        admin = _make_user(
            db, username="admin1", role="teacher", is_superadmin=True,
        )
        other_teacher = _make_user(db, username="t_other", role="teacher")
        course = _make_course(db, teacher=other_teacher)
        batch = _make_batch(db, course=course)
        _make_homework(db, batch=batch, filename="admin_test.pdf")
        db.session.commit()

        _create_file(upload_app, "homework", "admin_test.pdf")
        _login(uclient, admin)

        resp = uclient.get("/uploads/homework/admin_test.pdf")
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# 5 & 6. Teacher homework access
# ---------------------------------------------------------------------------

class TestTeacherHomeworkAccess:
    def test_teacher_can_access_own_course_homework(
        self, upload_app, uclient, db,
    ):
        """Teacher who owns the course can download a homework file."""
        teacher = _make_user(db, username="t_own_hw", role="teacher")
        course = _make_course(db, teacher=teacher)
        batch = _make_batch(db, course=course)
        _make_homework(db, batch=batch, filename="hw_own.pdf")
        db.session.commit()

        _create_file(upload_app, "homework", "hw_own.pdf")
        _login(uclient, teacher)

        resp = uclient.get("/uploads/homework/hw_own.pdf")
        assert resp.status_code == 200

    def test_teacher_cannot_access_other_teachers_homework(
        self, upload_app, uclient, db,
    ):
        """A teacher who does not own the course gets 403."""
        owner = _make_user(db, username="t_owner_hw", role="teacher")
        intruder = _make_user(db, username="t_intruder_hw", role="teacher")
        course = _make_course(db, teacher=owner)
        batch = _make_batch(db, course=course)
        _make_homework(db, batch=batch, filename="hw_other.pdf")
        db.session.commit()

        _create_file(upload_app, "homework", "hw_other.pdf")
        _login(uclient, intruder)

        resp = uclient.get("/uploads/homework/hw_other.pdf")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 7 & 8. Student homework access
# ---------------------------------------------------------------------------

class TestStudentHomeworkAccess:
    def test_enrolled_student_can_access_homework(
        self, upload_app, uclient, db,
    ):
        """A student enrolled in the course can download homework."""
        teacher = _make_user(db, username="t_hw_enr", role="teacher")
        student = _make_user(db, username="s_hw_enr", role="student")
        course = _make_course(db, teacher=teacher)
        batch = _make_batch(db, course=course)
        _make_homework(db, batch=batch, filename="hw_enrolled.pdf")
        _make_enrollment(db, student=student, course=course)
        db.session.commit()

        _create_file(upload_app, "homework", "hw_enrolled.pdf")
        _login(uclient, student)

        resp = uclient.get("/uploads/homework/hw_enrolled.pdf")
        assert resp.status_code == 200

    def test_unenrolled_student_gets_403(self, upload_app, uclient, db):
        """A student NOT enrolled in the course gets 403 for homework."""
        teacher = _make_user(db, username="t_hw_uen", role="teacher")
        student = _make_user(db, username="s_hw_uen", role="student")
        course = _make_course(db, teacher=teacher)
        batch = _make_batch(db, course=course)
        _make_homework(db, batch=batch, filename="hw_unenrolled.pdf")
        db.session.commit()

        _create_file(upload_app, "homework", "hw_unenrolled.pdf")
        _login(uclient, student)

        resp = uclient.get("/uploads/homework/hw_unenrolled.pdf")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 9 & 10 & 11. Study-material access
# ---------------------------------------------------------------------------

class TestTeacherStudyMaterialAccess:
    def test_teacher_can_access_own_study_material(
        self, upload_app, uclient, db,
    ):
        """Teacher who owns the course can download a study resource."""
        teacher = _make_user(db, username="t_own_sm", role="teacher")
        course = _make_course(db, teacher=teacher)
        _make_study_resource(db, course=course, filename="notes_own.pdf")
        db.session.commit()

        _create_file(upload_app, "study_materials", "notes_own.pdf")
        _login(uclient, teacher)

        resp = uclient.get("/uploads/study_materials/notes_own.pdf")
        assert resp.status_code == 200

    def test_teacher_cannot_access_other_teachers_study_material(
        self, upload_app, uclient, db,
    ):
        """A teacher who does not own the course gets 403 for study materials."""
        owner = _make_user(db, username="t_owner_sm", role="teacher")
        intruder = _make_user(db, username="t_intruder_sm", role="teacher")
        course = _make_course(db, teacher=owner)
        _make_study_resource(db, course=course, filename="notes_other.pdf")
        db.session.commit()

        _create_file(upload_app, "study_materials", "notes_other.pdf")
        _login(uclient, intruder)

        resp = uclient.get("/uploads/study_materials/notes_other.pdf")
        assert resp.status_code == 403


class TestStudentStudyMaterialAccess:
    def test_enrolled_student_can_access_study_material(
        self, upload_app, uclient, db,
    ):
        """A student enrolled in the course can download study materials."""
        teacher = _make_user(db, username="t_sm_enr", role="teacher")
        student = _make_user(db, username="s_sm_enr", role="student")
        course = _make_course(db, teacher=teacher)
        _make_study_resource(db, course=course, filename="notes_enrolled.pdf")
        _make_enrollment(db, student=student, course=course)
        db.session.commit()

        _create_file(upload_app, "study_materials", "notes_enrolled.pdf")
        _login(uclient, student)

        resp = uclient.get("/uploads/study_materials/notes_enrolled.pdf")
        assert resp.status_code == 200

    def test_unenrolled_student_gets_403_study_material(
        self, upload_app, uclient, db,
    ):
        """A student NOT enrolled in the course gets 403 for study materials."""
        teacher = _make_user(db, username="t_sm_uen", role="teacher")
        student = _make_user(db, username="s_sm_uen", role="student")
        course = _make_course(db, teacher=teacher)
        _make_study_resource(db, course=course, filename="notes_unenrolled.pdf")
        db.session.commit()

        _create_file(upload_app, "study_materials", "notes_unenrolled.pdf")
        _login(uclient, student)

        resp = uclient.get("/uploads/study_materials/notes_unenrolled.pdf")
        assert resp.status_code == 403
