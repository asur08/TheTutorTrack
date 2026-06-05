"""Tests for multi-tenancy services, decorators, and plan limits."""

import datetime
import pytest
from flask import Response, make_response
from werkzeug.security import generate_password_hash

from app.models import Institute, InstituteTeacher, InstituteInvitation, User, CourseClass
from app.services import InstituteService, DataScopingService, SubscriptionService
from app.plan_limits import can_create_course, can_add_student, get_plan_config


@pytest.fixture()
def app_with_institute_routes(app, db):
    """Register temporary test routes to exercise institute decorators."""
    from app.decorators import institute_admin_required, institute_scope_required
    from flask_login import login_required

    if "test_inst_admin" not in app.view_functions:
        original_got_first_request = app._got_first_request
        app._got_first_request = False
        try:
            @app.route("/test-inst-admin")
            @login_required
            @institute_admin_required
            def test_inst_admin():
                return "inst-admin-ok"

            @app.route("/test-inst-scope/<int:class_id>")
            @login_required
            @institute_scope_required(CourseClass, id_param="class_id")
            def test_inst_scope(class_id):
                return "inst-scope-ok"

            @app.route("/api/test-inst-admin")
            @login_required
            @institute_admin_required
            def api_inst_admin():
                return {"status": "ok"}

            @app.route("/api/test-inst-scope/<int:class_id>")
            @login_required
            @institute_scope_required(CourseClass, id_param="class_id")
            def api_inst_scope(class_id):
                return {"status": "ok"}
        finally:
            app._got_first_request = original_got_first_request

    return app


def _make_user(db, username, primary_institute_id=None, institute_admin_of=None, plan_type="starter"):
    user = User(
        username=username,
        password_hash=generate_password_hash("test-pass"),
        role="teacher",
        primary_institute_id=primary_institute_id,
        institute_admin_of=institute_admin_of,
        plan_type=plan_type,
        is_verified=True,
        is_approved=True,
    )
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)


class TestInstituteService:
    def test_create_institute(self, db):
        admin = _make_user(db, "inst_admin_test")
        inst = InstituteService.create_institute("Test Institute", admin.id, "123 Main St", "logo.png")
        
        assert inst.id is not None
        assert inst.name == "Test Institute"
        assert inst.admin_user_id == admin.id
        
        # Verify relationship update
        db.session.refresh(admin)
        assert admin.primary_institute_id == inst.id
        assert admin.institute_admin_of == inst.id
        
        # Verify coordinator membership
        membership = InstituteTeacher.query.filter_by(institute_id=inst.id, user_id=admin.id).first()
        assert membership is not None
        assert membership.role == "coordinator"

    def test_invitation_flow(self, db):
        admin = _make_user(db, "inviter_test")
        inst = InstituteService.create_institute("Invite Inst", admin.id)
        
        # Create invitation
        inv = InstituteService.invite_teacher(inst.id, "invited@test.com", "instructor", admin.id)
        assert inv.id is not None
        assert inv.token is not None
        assert inv.email == "invited@test.com"
        
        # Accept invitation
        invitee = _make_user(db, "invitee_test")
        success, msg = InstituteService.accept_invitation(inv.token, invitee.id)
        assert success is True
        assert msg == "Invitation accepted successfully"
        
        # Verify membership
        db.session.refresh(invitee)
        assert invitee.primary_institute_id == inst.id
        membership = InstituteTeacher.query.filter_by(institute_id=inst.id, user_id=invitee.id).first()
        assert membership is not None
        assert membership.role == "instructor"

    def test_invitation_expiry(self, db):
        admin = _make_user(db, "expiry_inviter")
        inst = InstituteService.create_institute("Expiry Inst", admin.id)
        inv = InstituteService.invite_teacher(inst.id, "expires@test.com", "instructor", admin.id)
        
        # Backdate the invitation expiry
        inv.expires_at = datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=1)
        db.session.commit()
        
        invitee = _make_user(db, "expires_invitee")
        success, msg = InstituteService.accept_invitation(inv.token, invitee.id)
        assert success is False
        assert msg == "Invitation expired"

    def test_remove_teacher(self, db):
        admin = _make_user(db, "remove_inviter")
        inst = InstituteService.create_institute("Remove Inst", admin.id)
        
        teacher = _make_user(db, "removable_teacher", primary_institute_id=inst.id)
        membership = InstituteTeacher(institute_id=inst.id, user_id=teacher.id, role="instructor")
        db.session.add(membership)
        db.session.commit()
        
        assert InstituteService.remove_teacher(inst.id, teacher.id) is True
        db.session.refresh(teacher)
        assert teacher.primary_institute_id is None
        assert InstituteTeacher.query.filter_by(institute_id=inst.id, user_id=teacher.id).first() is None


class TestSubscriptionService:
    def test_activate_institute_plan(self, db):
        admin = _make_user(db, "sub_admin")
        inst = InstituteService.create_institute("Sub Inst", admin.id)
        
        success = SubscriptionService.activate_institute_plan(inst.id, "center", "sub_12345")
        assert success is True
        
        db.session.refresh(inst)
        db.session.refresh(admin)
        assert inst.subscription_plan == "center"
        assert inst.razorpay_subscription_id == "sub_12345"
        assert admin.plan_type == "center"
        assert admin.ai_credits == 800  # Center plan default


class TestPlanLimits:
    def test_institute_limits_enforced(self, db):
        admin = _make_user(db, "limit_admin")
        inst = InstituteService.create_institute("Limits Inst", admin.id)
        SubscriptionService.activate_institute_plan(inst.id, "starter") # max_courses = 1
        
        # Verify plan config uses institute plan
        db.session.refresh(admin)
        cfg = get_plan_config(admin)
        assert cfg['max_courses'] == 1
        
        # Create course for admin
        course = CourseClass(grade_level=10, subject="Math", user_id=admin.id, institute_id=inst.id)
        db.session.add(course)
        db.session.commit()
        
        # Check course limit for admin
        allowed, reason = can_create_course(admin)
        assert allowed is False
        assert "limit of 1 class" in reason
        
        # Create another teacher in institute
        teacher = _make_user(db, "limit_teacher", primary_institute_id=inst.id)
        membership = InstituteTeacher(institute_id=inst.id, user_id=teacher.id, role="instructor")
        db.session.add(membership)
        db.session.commit()
        
        # Check course limit for other teacher (should also be blocked because institute limit is reached)
        allowed_t, reason_t = can_create_course(teacher)
        assert allowed_t is False
        assert "limit of 1 class" in reason_t


class TestInstituteDecorators:
    def test_institute_admin_required_blocks_non_admin(self, app_with_institute_routes, db):
        client = app_with_institute_routes.test_client()
        admin = _make_user(db, "dec_admin")
        inst = InstituteService.create_institute("Dec Inst", admin.id)
        
        teacher = _make_user(db, "dec_teacher", primary_institute_id=inst.id)
        membership = InstituteTeacher(institute_id=inst.id, user_id=teacher.id, role="instructor")
        db.session.add(membership)
        db.session.commit()
        
        # Test web route redirect
        _login(client, teacher)
        resp = client.get("/test-inst-admin")
        assert resp.status_code == 302
        assert "teacher/dashboard" in resp.headers["Location"]
        
        # Test API JSON response
        resp_api = client.get("/api/test-inst-admin")
        assert resp_api.status_code == 403
        assert resp_api.json["error"] == "Forbidden"

    def test_institute_admin_required_allows_admin(self, app_with_institute_routes, db):
        client = app_with_institute_routes.test_client()
        admin = _make_user(db, "dec_admin_allowed")
        inst = InstituteService.create_institute("Dec Allowed Inst", admin.id)
        
        _login(client, admin)
        resp = client.get("/test-inst-admin")
        assert resp.status_code == 200
        assert resp.data == b"inst-admin-ok"

    def test_scope_decorator_blocks_cross_institute(self, app_with_institute_routes, db):
        client = app_with_institute_routes.test_client()
        admin1 = _make_user(db, "admin1")
        inst1 = InstituteService.create_institute("Inst 1", admin1.id)
        
        admin2 = _make_user(db, "admin2")
        inst2 = InstituteService.create_institute("Inst 2", admin2.id)
        
        # Class owned by Inst 1
        course = CourseClass(grade_level=10, subject="Math", user_id=admin1.id, institute_id=inst1.id)
        db.session.add(course)
        db.session.commit()
        
        # Admin 2 tries to access Inst 1 class
        _login(client, admin2)
        resp = client.get(f"/test-inst-scope/{course.id}")
        assert resp.status_code == 302
        assert "teacher/dashboard" in resp.headers["Location"]
        
        resp_api = client.get(f"/api/test-inst-scope/{course.id}")
        assert resp_api.status_code == 403
        assert resp_api.json["error"] == "Forbidden"

    def test_scope_decorator_allows_valid_institute(self, app_with_institute_routes, db):
        client = app_with_institute_routes.test_client()
        admin1 = _make_user(db, "admin1_ok")
        inst1 = InstituteService.create_institute("Inst 1 Ok", admin1.id)
        
        course = CourseClass(grade_level=10, subject="Physics", user_id=admin1.id, institute_id=inst1.id)
        db.session.add(course)
        db.session.commit()
        
        _login(client, admin1)
        resp = client.get(f"/test-inst-scope/{course.id}")
        assert resp.status_code == 200
        assert resp.data == b"inst-scope-ok"
