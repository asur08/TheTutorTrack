import pytest
import io
import datetime
from app import app, db, User, CourseClass, Batch, StudentProfile, ParentInteraction

def test_branded_reports_tier_gating_starter(client):
    # Create a Starter teacher
    starter_teacher = User.query.filter_by(username='starter_teacher@test.com').first()
    if not starter_teacher:
        starter_teacher = User(
            username='starter_teacher@test.com',
            password_hash='hash',
            role='teacher',
            plan_type='starter',
            app_metadata_json='{}'
        )
        db.session.add(starter_teacher)
    else:
        starter_teacher.plan_type = 'starter'
    db.session.commit()

    # Test Starter tier
    with client.session_transaction() as sess:
        sess['_user_id'] = str(starter_teacher.id)
    
    # Try uploading logo on Starter tier
    resp = client.post(
        '/settings/upload_logo',
        data={'logo': (io.BytesIO(b"dummy_data"), 'logo.png')},
        content_type='multipart/form-data',
        follow_redirects=True
    )
    assert resp.status_code == 200
    # Starter tier app_metadata_json should still be empty or not contain the logo
    db.session.refresh(starter_teacher)
    assert starter_teacher.app_metadata.get('logo_url') is None


def test_branded_reports_tier_gating_enterprise(client):
    # Create an Enterprise teacher
    enterprise_teacher = User.query.filter_by(username='enterprise_teacher@test.com').first()
    if not enterprise_teacher:
        enterprise_teacher = User(
            username='enterprise_teacher@test.com',
            password_hash='hash',
            role='teacher',
            plan_type='enterprise',
            app_metadata_json='{}'
        )
        db.session.add(enterprise_teacher)
    else:
        enterprise_teacher.plan_type = 'enterprise'
    db.session.commit()

    # Test Enterprise tier
    with client.session_transaction() as sess:
        sess['_user_id'] = str(enterprise_teacher.id)
    
    resp = client.post(
        '/settings/upload_logo',
        data={'logo': (io.BytesIO(b"dummy_data"), 'logo.png')},
        content_type='multipart/form-data',
        follow_redirects=True
    )
    assert resp.status_code == 200
    # Enterprise tier should have saved the logo successfully
    db.session.refresh(enterprise_teacher)
    assert enterprise_teacher.app_metadata.get('logo_url') is not None
    assert "logo_" in enterprise_teacher.app_metadata.get('logo_url')


def test_bulk_student_onboarding(client):
    # Setup Enterprise teacher
    teacher = User.query.filter_by(username='bulk_teacher@test.com').first()
    if not teacher:
        teacher = User(
            username='bulk_teacher@test.com',
            password_hash='hash',
            role='teacher',
            plan_type='enterprise',
            app_metadata_json='{}'
        )
        db.session.add(teacher)
        db.session.commit()

    # Setup Course & Batch
    course = CourseClass.query.filter_by(class_code='PHY12').first()
    if not course:
        course = CourseClass(grade_level=12, subject='Physics', user_id=teacher.id, class_code='PHY12')
        db.session.add(course)
        db.session.commit()

    batch = Batch.query.filter_by(name='Astro batch', course_class_id=course.id).first()
    if not batch:
        batch = Batch(name='Astro batch', course_class_id=course.id)
        db.session.add(batch)
        db.session.commit()
    else:
        StudentProfile.query.filter_by(batch_id=batch.id).delete()
        db.session.commit()

    # Authenticate as teacher
    with client.session_transaction() as sess:
        sess['_user_id'] = str(teacher.id)

    # Valid CSV content: headers + rows
    csv_data = b"name,age\nAlice Smith,17\nBob Jones,18\nCharlie Brown,16\n"
    
    # Perform bulk onboarding POST
    resp = client.post(
        f'/batch/{batch.id}/bulk_onboard',
        data={'csv_file': (io.BytesIO(csv_data), 'students.csv')},
        content_type='multipart/form-data',
        follow_redirects=True
    )
    
    assert resp.status_code == 200
    
    # Verify students were created in the database under this batch
    students = StudentProfile.query.filter_by(batch_id=batch.id).all()
    assert len(students) == 3
    student_names = [s.name for s in students]
    assert 'Alice Smith' in student_names
    assert 'Bob Jones' in student_names
    assert 'Charlie Brown' in student_names


def test_parent_teacher_interaction_flow(client):
    # Setup parent, teacher, course, batch, student
    parent = User.query.filter_by(username='parent@test.com').first()
    if not parent:
        parent = User(username='parent@test.com', password_hash='hash', role='parent')
        db.session.add(parent)
    else:
        parent.role = 'parent'
    db.session.commit()

    teacher = User.query.filter_by(username='interact_teacher@test.com').first()
    if not teacher:
        teacher = User(username='interact_teacher@test.com', password_hash='hash', role='teacher', plan_type='enterprise', is_approved=True)
        db.session.add(teacher)
    else:
        teacher.role = 'teacher'
        teacher.is_approved = True
        teacher.plan_type = 'enterprise'
    db.session.commit()

    course = CourseClass.query.filter_by(class_code='CHEM11').first()
    if not course:
        course = CourseClass(grade_level=11, subject='Chemistry', user_id=teacher.id, class_code='CHEM11')
        db.session.add(course)
        db.session.commit()

    batch = Batch.query.filter_by(name='Chem Batch A', course_class_id=course.id).first()
    if not batch:
        batch = Batch(name='Chem Batch A', course_class_id=course.id)
        db.session.add(batch)
        db.session.commit()

    # Create linked student
    student = StudentProfile.query.filter_by(name='Tommy Hilfiger', batch_id=batch.id).first()
    if not student:
        student = StudentProfile(name='Tommy Hilfiger', age=15, batch_id=batch.id, parent_id=parent.id, family_access_code='FAM123')
        db.session.add(student)
        db.session.commit()
    else:
        ParentInteraction.query.filter_by(student_id=student.id).delete()
        db.session.commit()

    # --- Phase 1: Parent Submits Interaction ---
    with client.session_transaction() as sess:
        sess['_user_id'] = str(parent.id)

    # Post an interaction message
    interact_data = {
        'category': 'progress_note',
        'message': 'Hi, Tommy is working hard but wanted to ask if he could get extra algebra worksheets.'
    }
    resp = client.post(f'/parent/student/{student.id}/interact', data=interact_data, follow_redirects=True)
    assert resp.status_code == 200

    # Verify interaction database record
    interaction = ParentInteraction.query.filter_by(student_id=student.id).first()
    assert interaction is not None
    assert interaction.message == interact_data['message']
    assert interaction.category == 'progress_note'
    assert interaction.is_resolved is False

    # --- Phase 2: Teacher Views Inbox & Replies ---
    from flask import g
    if hasattr(g, '_login_user'):
        del g._login_user
    with client.session_transaction() as sess:
        sess.clear()
        sess['_user_id'] = str(teacher.id)

    # Get teacher inbox page
    inbox_resp = client.get('/teacher/inbox')
    assert inbox_resp.status_code == 200
    assert b'Hi, Tommy is working hard' in inbox_resp.data

    # Reply to parent message
    reply_data = {'reply': 'Absolutely! I will hand him a package of Algebra practice worksheets tomorrow.'}
    reply_resp = client.post(f'/teacher/interaction/{interaction.id}/reply', data=reply_data, follow_redirects=True)
    assert reply_resp.status_code == 200

    # Verify interaction status changes
    db.session.refresh(interaction)
    assert interaction.is_resolved is True
    assert interaction.reply == reply_data['reply']
    assert interaction.resolved_at is not None

    # --- Phase 3: Parent Views Reply on Dashboard ---
    if hasattr(g, '_login_user'):
        del g._login_user
    with client.session_transaction() as sess:
        sess.clear()
        sess['_user_id'] = str(parent.id)

    dash_resp = client.get('/parent/dashboard')
    assert dash_resp.status_code == 200
    assert b'Resolved' in dash_resp.data
    assert b'Absolutely! I will hand him a package' in dash_resp.data

