"""Tests for Phase 4 & 5: Multi-tenant data scoping and authorization checks."""

import pytest
from flask import url_for
from werkzeug.security import generate_password_hash

from app.models import Institute, InstituteTeacher, CourseClass, Batch, StudentProfile, User
from app.services import InstituteService, DataScopingService


def _make_user(db, username, primary_institute_id=None, institute_admin_of=None):
    user = User(
        username=username,
        password_hash=generate_password_hash("test-pass"),
        role="teacher",
        primary_institute_id=primary_institute_id,
        institute_admin_of=institute_admin_of,
        plan_type="starter",
        is_verified=True,
        is_approved=True,
    )
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)


def test_solo_teacher_scoping(client, db):
    """Verify that solo teachers (no institute) only see/access their own resources."""
    teacher1 = _make_user(db, "solo_teacher_1")
    teacher2 = _make_user(db, "solo_teacher_2")

    # Create course for teacher 1
    course1 = CourseClass(grade_level=10, subject="Math", user_id=teacher1.id)
    db.session.add(course1)
    
    # Create course for teacher 2
    course2 = CourseClass(grade_level=12, subject="Science", user_id=teacher2.id)
    db.session.add(course2)
    db.session.commit()

    # Verify DataScopingService scopes correctly
    t1_courses = DataScopingService.scope_courses(teacher1).all()
    assert len(t1_courses) == 1
    assert t1_courses[0].id == course1.id

    t2_courses = DataScopingService.scope_courses(teacher2).all()
    assert len(t2_courses) == 1
    assert t2_courses[0].id == course2.id

    # Verify has_resource_access
    assert DataScopingService.has_resource_access(teacher1, CourseClass, course1.id) is True
    assert DataScopingService.has_resource_access(teacher1, CourseClass, course2.id) is False
    assert DataScopingService.has_resource_access(teacher2, CourseClass, course2.id) is True
    assert DataScopingService.has_resource_access(teacher2, CourseClass, course1.id) is False

    # Verify endpoint returns Forbidden/Redirect when accessing each other's classes
    _login(client, teacher1)
    resp = client.get(f"/course/{course2.id}")
    assert resp.status_code == 403


def test_shared_institute_access(client, db):
    """Verify that teachers in the same institute can access each other's scoped resources."""
    admin = _make_user(db, "inst_admin")
    inst = InstituteService.create_institute("Shared Inst", admin.id)
    
    # Add another teacher to the same institute
    instructor = _make_user(db, "inst_instructor", primary_institute_id=inst.id)
    membership = InstituteTeacher(institute_id=inst.id, user_id=instructor.id, role="instructor")
    db.session.add(membership)
    db.session.commit()

    db.session.refresh(admin)
    db.session.refresh(instructor)

    # Admin creates course scoped to the institute
    course = CourseClass(grade_level=11, subject="Physics", user_id=admin.id, institute_id=inst.id)
    db.session.add(course)
    db.session.commit()

    # Instructor should have access since they are in the same institute
    assert DataScopingService.has_resource_access(instructor, CourseClass, course.id) is True
    
    # Instructor should see course in scoped listing
    inst_courses = DataScopingService.scope_courses(instructor).all()
    assert len(inst_courses) == 1
    assert inst_courses[0].id == course.id

    # Instructor accessing route should succeed (200)
    _login(client, instructor)
    resp = client.get(f"/course/{course.id}")
    assert resp.status_code == 200


def test_cross_institute_isolation_admin1(client, db):
    """Verify that a teacher in Inst 1 cannot access Inst 2 resources."""
    admin1 = _make_user(db, "inst1_admin")
    inst1 = InstituteService.create_institute("Inst 1", admin1.id)
    
    admin2 = _make_user(db, "inst2_admin")
    inst2 = InstituteService.create_institute("Inst 2", admin2.id)

    db.session.refresh(admin1)
    db.session.refresh(admin2)

    # Course in Inst 1
    course1 = CourseClass(grade_level=10, subject="Chemistry", user_id=admin1.id, institute_id=inst1.id)
    db.session.add(course1)

    # Course in Inst 2
    course2 = CourseClass(grade_level=11, subject="Biology", user_id=admin2.id, institute_id=inst2.id)
    db.session.add(course2)
    db.session.commit()

    # Endpoint isolation
    _login(client, admin1)
    resp = client.get(f"/course/{course2.id}")
    assert resp.status_code == 403


def test_cross_institute_isolation_admin2(client, db):
    """Verify that a teacher in Inst 2 cannot access Inst 1 resources."""
    admin1 = _make_user(db, "inst1_admin")
    inst1 = InstituteService.create_institute("Inst 1", admin1.id)
    
    admin2 = _make_user(db, "inst2_admin")
    inst2 = InstituteService.create_institute("Inst 2", admin2.id)

    db.session.refresh(admin1)
    db.session.refresh(admin2)

    # Course in Inst 1
    course1 = CourseClass(grade_level=10, subject="Chemistry", user_id=admin1.id, institute_id=inst1.id)
    db.session.add(course1)

    # Course in Inst 2
    course2 = CourseClass(grade_level=11, subject="Biology", user_id=admin2.id, institute_id=inst2.id)
    db.session.add(course2)
    db.session.commit()

    # Endpoint isolation
    _login(client, admin2)
    resp = client.get(f"/course/{course1.id}")
    assert resp.status_code == 403


def test_batch_and_student_scoping(client, db):
    """Verify scoping rules propagate down to Batches and Students."""
    admin1 = _make_user(db, "inst1_admin_batch")
    inst1 = InstituteService.create_institute("Inst 1", admin1.id)
    
    admin2 = _make_user(db, "inst2_admin_batch")
    inst2 = InstituteService.create_institute("Inst 2", admin2.id)

    db.session.refresh(admin1)
    db.session.refresh(admin2)

    # Create courses
    course1 = CourseClass(grade_level=10, subject="English", user_id=admin1.id, institute_id=inst1.id)
    course2 = CourseClass(grade_level=11, subject="History", user_id=admin2.id, institute_id=inst2.id)
    db.session.add(course1)
    db.session.add(course2)
    db.session.flush()

    # Create batches
    batch1 = Batch(name="Batch A", course_class_id=course1.id, institute_id=inst1.id)
    batch2 = Batch(name="Batch B", course_class_id=course2.id, institute_id=inst2.id)
    db.session.add(batch1)
    db.session.add(batch2)
    db.session.flush()

    # Create student profiles
    student1 = StudentProfile(name="Alice", batch_id=batch1.id, family_access_code="ALICE1", institute_id=inst1.id)
    student2 = StudentProfile(name="Bob", batch_id=batch2.id, family_access_code="BOB222", institute_id=inst2.id)
    db.session.add(student1)
    db.session.add(student2)
    db.session.commit()

    # Batch scoping checks
    assert DataScopingService.has_resource_access(admin1, Batch, batch1.id) is True
    assert DataScopingService.has_resource_access(admin1, Batch, batch2.id) is False

    # Student scoping checks
    assert DataScopingService.has_resource_access(admin1, StudentProfile, student1.id) is True
    assert DataScopingService.has_resource_access(admin1, StudentProfile, student2.id) is False

    # Endpoint verify on batch route
    _login(client, admin1)
    resp = client.get(f"/batch/{batch2.id}")
    assert resp.status_code == 403
