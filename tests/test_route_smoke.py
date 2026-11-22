from app import User

def _make_and_login_user(client, db, role, username):
    user = User.query.filter_by(username=username).first()
    if not user:
        from werkzeug.security import generate_password_hash
        user = User(
            username=username,
            password_hash=generate_password_hash("pass1234"),
            role=role,
            is_verified=True,
            is_approved=True,
            has_completed_profile_onboarding=True
        )
        db.session.add(user)
        db.session.commit()
    else:
        # Force active and onboarding complete
        user.is_verified = True
        user.is_approved = True
        user.has_completed_profile_onboarding = True
        db.session.commit()

    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)
    return user

def test_route_smoke_unauthenticated(client, app):
    """Test all static GET routes without authentication.
    They should return 200, 302, 401, or 403, but NEVER 500.
    """
    for rule in app.url_map.iter_rules():
        # Only test GET routes with no URL parameters
        if "GET" in rule.methods and not rule.arguments:
            if rule.rule.startswith('/static') or 'testing' in rule.rule:
                continue

            resp = client.get(rule.rule)
            assert resp.status_code != 500, f"Route {rule.rule} returned 500 Internal Server Error!"

def test_role_dashboards_smoke(client, db, app):
    """Test dashboards and main portals for each role. None should return 500."""
    role_routes = [
        ('teacher', 'teacher_demo@test.com', '/teacher/dashboard'),
        ('student', 'student_demo@test.com', '/student-dashboard'),
        ('parent', 'parent_demo@test.com', '/parent-dashboard'),
        ('admin', 'admin_demo@test.com', '/admin/dashboard'),
    ]

    for role, email, route in role_routes:
        _make_and_login_user(client, db, role, email)
        resp = client.get(route)
        assert resp.status_code != 500, f"Dashboard route {route} returned 500 for role '{role}'!"

def test_template_url_for_endpoints_valid(app):
    """Ensure all static url_for calls in html templates point to valid registered endpoints.
    Prevents regressions such as BuildError: Could not build url for endpoint 'teacher.teacher_ledger'
    (Sentry issue PYTHON-FLASK-F).
    """
    import os
    import re

    template_dir = os.path.join(os.getcwd(), 'templates')
    endpoints = set(app.view_functions.keys())
    url_pattern = re.compile(r"url_for\(\s*['\"]([a-zA-Z0-9_\.]+)['\"]")
    broken = []

    for root, _, files in os.walk(template_dir):
        for f in files:
            if f.endswith(('.html', '.jinja')):
                path = os.path.join(root, f)
                with open(path, 'r', encoding='utf-8', errors='ignore') as fp:
                    content = fp.read()
                # Strip Jinja comments {# ... #}
                content = re.sub(r'\{#.*?#\}', '', content, flags=re.DOTALL)
                matches = url_pattern.findall(content)
                for ep in matches:
                    if ep == 'static' or ep.startswith('static.'):
                        continue
                    if ep not in endpoints:
                        rel_path = os.path.relpath(path, os.getcwd())
                        broken.append((rel_path, ep))

    assert not broken, f"Found broken url_for endpoints in templates: {broken}"

def test_student_records_view_and_toggle_fee(client, db):
    """Test that student records view renders with enrolled students without url_for BuildErrors,
    and verify the toggle_fee endpoint toggles fee_status correctly.
    """
    from app.models.course import CourseClass
    from app.models.student import Student

    teacher = _make_and_login_user(client, db, 'teacher', 'teacher_records@test.com')
    course = CourseClass(
        grade_level=10,
        subject="Physics",
        user_id=teacher.id,
        monthly_fee=600,
    )
    db.session.add(course)
    db.session.commit()

    student = Student(
        name="John Doe",
        roll_number="101",
        course_id=course.id,
        fee_status=False
    )
    db.session.add(student)
    db.session.commit()

    # GET /student-records should render student_records.html with student and valid buttons
    resp = client.get('/student-records')
    assert resp.status_code == 200
    assert b"John Doe" in resp.data
    assert b"Mark Paid" in resp.data

    # POST toggle_fee should flip fee_status to True
    resp_toggle = client.post(f'/teacher/student/{student.id}/toggle_fee', follow_redirects=True)
    assert resp_toggle.status_code == 200
    db.session.refresh(student)
    assert student.fee_status is True
    assert b"Mark Pending" in resp_toggle.data
