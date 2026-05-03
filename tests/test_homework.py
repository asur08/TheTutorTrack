import pytest
from app import app, db, User, Homework, CourseClass, Batch, HomeworkStatus
import datetime

@pytest.fixture
def client():
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    ctx = app.app_context()
    ctx.push()
    yield app.test_client()
    ctx.pop()

def test_homework_creation_and_listing(client):
        # Clean up or setup a test user, course, and batch
        teacher = User.query.filter_by(username='teacher@test.com').first()
        if not teacher:
            teacher = User(username='teacher@test.com', password_hash='hash', role='teacher')
            db.session.add(teacher)
            db.session.commit()
            
        # Create a course
        course = CourseClass.query.filter_by(user_id=teacher.id).first()
        if not course:
            course = CourseClass(grade_level=10, subject='Mathematics', user_id=teacher.id, class_code='TEST01')
            db.session.add(course)
            db.session.commit()
            
        # Create a batch
        batch = Batch.query.filter_by(course_class_id=course.id).first()
        if not batch:
            batch = Batch(name='Algebra Prep', course_class_id=course.id)
            db.session.add(batch)
            db.session.commit()

        # Login as teacher
        with client.session_transaction() as sess:
            sess['_user_id'] = str(teacher.id)

        # GET Homework Page
        resp = client.get('/homework')
        assert resp.status_code == 200
        assert b'Homework' in resp.data

        # POST New Homework
        data = {
            'batch_id': str(batch.id),
            'title': 'Test Problem Solving',
            'description': 'Solve these algebraic equations.',
            'due_date': '2026-06-01',
            'topic_name': 'Algebra'
        }
        post_resp = client.post('/homework', data=data, follow_redirects=True)
        assert post_resp.status_code == 200
        assert b'Test Problem Solving' in post_resp.data

        # Check if the database contains the homework
        hw = Homework.query.filter_by(title='Test Problem Solving').first()
        assert hw is not None
        assert hw.topic_name == 'Algebra'
        assert hw.description == 'Solve these algebraic equations.'
        assert hw.due_date == datetime.date(2026, 6, 1)

        print("All homework and assignments tests passed successfully.")

def test_api_homework_deduplication(client):
    teacher = User.query.filter_by(username='teacher@test.com').first()
    if not teacher:
        teacher = User(username='teacher@test.com', password_hash='hash', role='teacher')
        db.session.add(teacher)
        db.session.commit()
    course = CourseClass.query.filter_by(user_id=teacher.id).first()
    if not course:
        course = CourseClass(grade_level=10, subject='Mathematics', user_id=teacher.id, class_code='TEST01')
        db.session.add(course)
        db.session.commit()
    batch = Batch.query.filter_by(course_class_id=course.id).first()
    if not batch:
        batch = Batch(name='Algebra Prep', course_class_id=course.id)
        db.session.add(batch)
        db.session.commit()

    with client.session_transaction() as sess:
        sess['_user_id'] = str(teacher.id)

    import io
    test_file_content = b"sample test file content"
    data = {
        'batch_id': str(batch.id),
        'title': 'API Test HW with file',
        'description': 'Solve these API questions.',
        'due_date': '2026-06-01',
        'topic_name': 'Calculus',
        'additional_material': (io.BytesIO(test_file_content), 'testfile.pdf')
    }
    resp = client.post('/api/homework/create', data=data, content_type='multipart/form-data')
    assert resp.status_code == 201
    res_json = resp.get_json()
    assert res_json['success'] is True

    # Same file, new assignment to verify deduplication
    data2 = {
        'batch_id': str(batch.id),
        'title': 'API Test HW 2 with same file',
        'description': 'Solve these API questions part 2.',
        'due_date': '2026-06-02',
        'topic_name': 'Calculus',
        'additional_material': (io.BytesIO(test_file_content), 'testfile.pdf')
    }
    resp2 = client.post('/api/homework/create', data=data2, content_type='multipart/form-data')
    assert resp2.status_code == 201

    hw1 = Homework.query.filter_by(title='API Test HW with file').first()
    hw2 = Homework.query.filter_by(title='API Test HW 2 with same file').first()
    assert hw1 is not None
    assert hw2 is not None
    assert hw1.file_hash is not None
    assert hw1.file_hash == hw2.file_hash
    assert hw1.resource_url == hw2.resource_url

