import datetime
from unittest.mock import patch
from app.models.user import User
from app.models.assessment import Homework, HomeworkStatus, Exam, Score
from app.models.course import CourseClass, Batch
from app.models.student import StudentProfile
from app.models.attendance import Attendance, ClassSession


def test_teacher_extend_homework_success(client, db):
    # Setup teacher, course, batch, homework
    teacher = User(username='teacher_ext@test.com', password_hash='hash', role='teacher')
    db.session.add(teacher)
    db.session.commit()

    course = CourseClass(grade_level=10, subject='Physics', user_id=teacher.id, class_code='PHY101')
    db.session.add(course)
    db.session.commit()

    batch = Batch(name='Optics Batch', course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()

    student_user = User(username='student_ext@test.com', password_hash='hash', role='student')
    db.session.add(student_user)
    db.session.commit()

    sp = StudentProfile(
        name='Alex Student',
        batch_id=batch.id,
        student_user_id=student_user.id,
        family_access_code='FAM123',
        parent_phone='+1234567890'
    )
    db.session.add(sp)
    db.session.commit()

    original_due = datetime.date.today() + datetime.timedelta(days=2)
    hw = Homework(
        batch_id=batch.id,
        title='Lens Ray Tracing',
        description='Draw 3 ray diagrams',
        due_date=original_due
    )
    db.session.add(hw)
    db.session.commit()

    hs = HomeworkStatus(homework_id=hw.id, student_id=sp.id, is_completed=False)
    db.session.add(hs)
    db.session.commit()

    with client.session_transaction() as sess:
        sess['_user_id'] = str(teacher.id)

    new_due = datetime.date.today() + datetime.timedelta(days=7)

    with patch('app.services.whatsapp_service.whatsapp_service.send_homework_extended_alert') as mock_wa:
        mock_wa.return_value = True

        resp = client.post(
            f'/homework/{hw.id}/extend',
            json={'due_date': new_due.strftime('%Y-%m-%d'), 'notify_whatsapp': True}
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['success'] is True
        assert data['is_extended'] is True

        # Verify DB
        db.session.refresh(hw)
        assert hw.due_date == new_due
        assert hw.original_due_date == original_due
        assert hw.is_extended is True
        assert mock_wa.called


def test_teacher_extend_homework_unauthorized(client, db):
    other_teacher = User(username='other_t@test.com', password_hash='hash', role='teacher')
    student_user = User(username='student_user@test.com', password_hash='hash', role='student')
    db.session.add_all([other_teacher, student_user])
    db.session.commit()

    teacher = User(username='owner_t@test.com', password_hash='hash', role='teacher')
    db.session.add(teacher)
    db.session.commit()

    course = CourseClass(grade_level=9, subject='Biology', user_id=teacher.id)
    db.session.add(course)
    db.session.commit()

    batch = Batch(name='Bio Batch', course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()

    hw = Homework(batch_id=batch.id, title='Cell Division', due_date=datetime.date.today())
    db.session.add(hw)
    db.session.commit()

    # Try extending as student -> 403
    with client.session_transaction() as sess:
        sess['_user_id'] = str(student_user.id)
    resp = client.post(f'/homework/{hw.id}/extend', json={'due_date': '2026-12-01'})
    assert resp.status_code == 403

    # Try extending as unauthorized teacher -> 403
    with client.session_transaction() as sess:
        sess['_user_id'] = str(other_teacher.id)
    resp = client.post(f'/homework/{hw.id}/extend', json={'due_date': '2026-12-01'})
    assert resp.status_code == 403


def test_student_consolidated_update_board(client, db):
    # Setup teacher 1 (Math)
    teacher1 = User(username='math_teacher@test.com', password_hash='hash', role='teacher', display_name='Mr. Sharma')
    # Setup teacher 2 (Science)
    teacher2 = User(username='science_teacher@test.com', password_hash='hash', role='teacher', display_name='Dr. Rao')
    db.session.add_all([teacher1, teacher2])
    db.session.commit()

    # Courses & Batches
    math_course = CourseClass(grade_level=10, subject='Mathematics', user_id=teacher1.id)
    sci_course = CourseClass(grade_level=10, subject='Physics', user_id=teacher2.id)
    db.session.add_all([math_course, sci_course])
    db.session.commit()

    math_batch = Batch(name='Math 10A', course_class_id=math_course.id)
    sci_batch = Batch(name='Physics 10B', course_class_id=sci_course.id)
    db.session.add_all([math_batch, sci_batch])
    db.session.commit()

    # Student User & Profiles
    student_user = User(username='board_student@test.com', password_hash='hash', role='student', display_name='Rohan')
    db.session.add(student_user)
    db.session.commit()

    math_sp = StudentProfile(
        name='Rohan',
        batch_id=math_batch.id,
        student_user_id=student_user.id,
        family_access_code='FAM999'
    )
    sci_sp = StudentProfile(
        name='Rohan',
        batch_id=sci_batch.id,
        student_user_id=student_user.id,
        family_access_code='FAM998'
    )
    db.session.add_all([math_sp, sci_sp])
    db.session.commit()

    today = datetime.date.today()

    # 1. Homework from Math Teacher: due in 3 days, extended
    hw = Homework(
        batch_id=math_batch.id,
        title='Quadratic Equations Ex 4.2',
        description='Complete all word problems',
        due_date=today + datetime.timedelta(days=3),
        original_due_date=today + datetime.timedelta(days=1),
        is_extended=True
    )
    db.session.add(hw)
    db.session.commit()

    hs = HomeworkStatus(homework_id=hw.id, student_id=math_sp.id, is_completed=False)
    db.session.add(hs)

    # 2. Completed Homework past deadline -> Should be filtered out from active board
    old_hw = Homework(
        batch_id=math_batch.id,
        title='Polynomials Intro',
        due_date=today - datetime.timedelta(days=5)
    )
    db.session.add(old_hw)
    db.session.commit()
    old_hs = HomeworkStatus(homework_id=old_hw.id, student_id=math_sp.id, is_completed=True)
    db.session.add(old_hs)

    # 3. Test Announcement from Science Teacher: Upcoming Exam in 5 days
    exam = Exam(
        batch_id=sci_batch.id,
        name='Physics Midterm 1',
        date=today + datetime.timedelta(days=5),
        total_marks=50
    )
    db.session.add(exam)
    db.session.commit()

    # 4. Scored Exam from Math Teacher
    math_exam = Exam(
        batch_id=math_batch.id,
        name='Algebra Unit Test',
        date=today - datetime.timedelta(days=2),
        total_marks=25
    )
    db.session.add(math_exam)
    db.session.commit()
    score = Score(
        exam_id=math_exam.id,
        student_id=math_sp.id,
        marks_obtained=22,
        drafted_message='Great performance on quadratic roots!'
    )
    db.session.add(score)

    # 5. Attendance Session (Must NOT appear on the board)
    session_rec = ClassSession(batch_id=math_batch.id, date=today, label='Algebra Lecture 1')
    db.session.add(session_rec)
    db.session.commit()
    att = Attendance(student_id=math_sp.id, session_id=session_rec.id, is_present=True)
    db.session.add(att)
    db.session.commit()

    # Login student
    with client.session_transaction() as sess:
        sess['_user_id'] = str(student_user.id)
        sess['student_profile_id'] = math_sp.id

    resp = client.get('/student-home')
    assert resp.status_code == 200
    html = resp.data.decode('utf-8')

    # Verify hero board elements are present
    assert 'Teacher Updates &amp; Lined Up Events' in html or 'Teacher Updates & Lined Up Events' in html
    assert 'Quadratic Equations Ex 4.2' in html
    assert 'Extended' in html
    assert 'Physics Midterm 1' in html
    assert 'Test in 5d' in html
    assert 'Algebra Unit Test — Test Score' in html
    assert 'Result: 22/25' in html

    # Verify old completed homework is NOT on the active board
    assert 'Polynomials Intro' not in html

    # Verify attendance is strictly excluded
    assert 'Algebra Lecture 1' not in html
