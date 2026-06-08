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
