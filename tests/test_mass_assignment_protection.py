"""Regression and static AST tests for mass-assignment & privilege-escalation protection."""

import ast
from pathlib import Path

import pytest
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models.user import AuditLog, User
from app.security import (
    MassAssignmentError,
    detect_privilege_escalation,
    extract_allowed_fields,
    safe_assign,
)


def _make_user(username, role="teacher", **kwargs):
    kwargs.setdefault("has_completed_profile_onboarding", True)
    user = User(
        username=username,
        password_hash=generate_password_hash("StrongPass123!"),
        role=role,
        is_verified=True,
        is_approved=True,
        **kwargs,
    )
    db.session.add(user)
    db.session.commit()
    return user


def _login_as(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)
        sess["_fresh"] = True


# ---------------------------------------------------------------------------
# Unit tests: detection, allowlist extraction, and model safe_update
# ---------------------------------------------------------------------------

def test_detect_privilege_escalation_variants():
    """Detect snake_case, camelCase, nested JSON, bracket notation, and role escalation."""
    allowed = {"username", "password", "role", "display_name"}

    assert detect_privilege_escalation(
        {"username": "a@b.com", "is_admin": True},
        allowed_fields=allowed,
        allowed_roles={"teacher", "student", "parent"},
    ) == ["is_admin"]

    assert detect_privilege_escalation(
        {"isAdmin": "true", "isSuperadmin": 1},
        allowed_fields=allowed,
        allowed_roles={"teacher", "student", "parent"},
    ) == ["is_admin", "is_superadmin"]

    assert detect_privilege_escalation(
        {"user": {"is_admin": True}},
        allowed_fields=allowed,
        allowed_roles={"teacher", "student", "parent"},
    ) == ["user.is_admin"]

    assert detect_privilege_escalation(
        {"user[is_superadmin]": "true"},
        allowed_fields=allowed,
        allowed_roles={"teacher", "student", "parent"},
    ) == ["user.is_superadmin"]

    assert detect_privilege_escalation(
        {"role": "admin"},
        allowed_fields=allowed,
        allowed_roles={"teacher", "student", "parent"},
    ) == ["role=admin"]

    assert detect_privilege_escalation(
        {"username": "a@b.com", "role": "teacher", "display_name": "Ada"},
        allowed_fields=allowed,
        allowed_roles={"teacher", "student", "parent"},
    ) == []


def test_extract_allowed_fields_strips_unknown_keys():
    """Deny-by-default extraction drops any key outside the allowlist."""
    cleaned = extract_allowed_fields(
        {"display_name": "Ada", "unexpected_col": "hacked", "is_admin": True},
        {"display_name", "email"},
    )
    assert cleaned == {"display_name": "Ada"}


def test_user_safe_update_blocks_protected_fields(app):
    """Model-level User.safe_update enforces allowlists and blocks privilege escalation."""
    with app.app_context():
        user = _make_user("model_guard@example.com", role="student")

        updated = user.safe_update({"display_name": "Updated Student"})
        assert updated == ["display_name"]
        assert user.display_name == "Updated Student"

        for bad_payload in (
            {"is_superadmin": True},
            {"role": "admin"},
            {"ai_credits": 99999},
            {"plan_type": "enterprise"},
            {"display_name": "Ok", "is_admin": True},
        ):
            with pytest.raises(MassAssignmentError):
                user.safe_update(bad_payload)

        assert user.role == "student"
        assert user.is_superadmin is False
        assert user.ai_credits == 10
        assert user.plan_type == "starter"


def test_safe_assign_non_strict_ignores_unknown(app):
    """Non-strict safe_assign skips disallowed fields without mutating them."""
    with app.app_context():
        user = _make_user("nonstrict@example.com", role="teacher")
        updated = safe_assign(
            user,
            {"display_name": "Prof X", "role": "admin", "is_superadmin": True},
            {"display_name"},
            strict=False,
        )
        assert updated == ["display_name"]
        assert user.display_name == "Prof X"
        assert user.role == "teacher"
        assert user.is_superadmin is False


# ---------------------------------------------------------------------------
# Integration tests: Signup mass-assignment attack scenarios
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("attack_fields", [
    {"is_admin": "true"},
    {"is_admin": "1"},
    {"isAdmin": "true"},
    {"is_superadmin": "true"},
    {"role": "admin"},
    {"role": "superadmin"},
    {"ai_credits": "99999"},
    {"plan_type": "enterprise"},
    {"is_verified": "true"},
    {"is_approved": "true"},
    {"primary_institute_id": "1"},
    {"institute_admin_of": "1"},
    {"paid_until": "2099-01-01"},
    {"user[is_admin]": "true"},
])
def test_signup_form_blocks_mass_assignment_and_logs_audit(client, app, attack_fields):
    """Attacker #51 sending is_admin/role=admin/etc. on /signup is blocked with 403 and audited."""
    payload = {
        "display_name": "User FiftyOne",
        "username": "attacker51@example.com",
        "password": "SpongeBob2026!Valid",
        "confirm_password": "SpongeBob2026!Valid",
        "role": "teacher",
    }
    payload.update(attack_fields)

    resp = client.post("/signup", data=payload, follow_redirects=False)
    assert resp.status_code == 403

    with app.app_context():
        user = User.query.filter_by(username="attacker51@example.com").first()
        assert user is None
        audit = AuditLog.query.filter_by(action="mass_assignment_blocked").first()
        assert audit is not None
        assert audit.status == "blocked"


def test_signup_json_blocks_is_admin_and_nested_role(client, app):
    """JSON signup payloads with is_admin or nested role: admin are blocked with 403 JSON."""
    for body in (
        {
            "name": "Hacker",
            "email": "json_hacker1@example.com",
            "password": "SpongeBob2026!Valid",
            "is_admin": True,
        },
        {
            "name": "Hacker",
            "email": "json_hacker2@example.com",
            "password": "SpongeBob2026!Valid",
            "role": "admin",
        },
        {
            "name": "Hacker",
            "email": "json_hacker3@example.com",
            "password": "SpongeBob2026!Valid",
            "user": {"is_admin": True},
        },
    ):
        resp = client.post("/signup", json=body)
        assert resp.status_code == 403
        data = resp.get_json()
        assert data["success"] is False
        assert data["blocked_fields"]

    with app.app_context():
        assert User.query.filter(
            User.username.in_([
                "json_hacker1@example.com",
                "json_hacker2@example.com",
                "json_hacker3@example.com",
            ])
        ).count() == 0


def test_legitimate_signup_still_works_and_has_no_admin_button(client, app):
    """Normal signup succeeds and never grants admin privileges or renders Super Admin nav."""
    resp = client.post(
        "/signup",
        data={
            "display_name": "Normal Teacher",
            "username": "normal_50@example.com",
            "password": "SpongeBob2026!Valid",
            "confirm_password": "SpongeBob2026!Valid",
            "role": "teacher",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "/verify/" in resp.headers["Location"]

    with app.app_context():
        user = User.query.filter_by(username="normal_50@example.com").first()
        assert user is not None
        assert user.role == "teacher"
        assert user.is_superadmin is False
        user.is_verified = True
        db.session.commit()
        uid = user.id

    with client.session_transaction() as sess:
        sess["_user_id"] = str(uid)
        sess["_fresh"] = True

    dash = client.get("/teacher/dashboard", follow_redirects=True)
    assert dash.status_code == 200
    assert b"Super Admin" not in dash.data
    assert client.get("/admin/dashboard", follow_redirects=False).status_code == 302


# ---------------------------------------------------------------------------
# Integration tests: OAuth, profile update, onboarding, reconcile, institute
# ---------------------------------------------------------------------------

def test_google_oauth_blocks_admin_role_and_is_admin_query(client, app):
    """GET /auth/google?role=admin or ?is_admin=true is rejected with 403."""
    assert client.get("/auth/google?role=admin").status_code == 403
    assert client.get("/auth/google?is_admin=true").status_code == 403


def test_update_profile_blocks_privilege_escalation(client, app):
    """POST /settings/update-profile rejects role, is_admin, is_superadmin, ai_credits, plan_type."""
    with app.app_context():
        teacher = _make_user("profile_attacker@example.com", role="teacher", ai_credits=10, plan_type="starter")
        tid = teacher.id

    _login_as(client, type("U", (), {"id": tid})())

    for bad in (
        {"display_name": "New", "is_admin": True},
        {"display_name": "New", "is_superadmin": True},
        {"display_name": "New", "role": "admin"},
        {"display_name": "New", "ai_credits": 99999},
        {"display_name": "New", "plan_type": "enterprise"},
    ):
        resp = client.post("/settings/update-profile", json=bad)
        assert resp.status_code == 403

    with app.app_context():
        refreshed = db.session.get(User, tid)
        assert refreshed.role == "teacher"
        assert refreshed.is_superadmin is False
        assert refreshed.ai_credits == 10
        assert refreshed.plan_type == "starter"


def test_onboarding_blocks_privilege_escalation(client, app):
    """POST /teacher/onboarding rejects is_superadmin=true or role=admin."""
    with app.app_context():
        teacher = _make_user("onboard_attacker@example.com", role="teacher", has_completed_profile_onboarding=False)
        tid = teacher.id

    _login_as(client, type("U", (), {"id": tid})())
    resp = client.post(
        "/teacher/onboarding",
        data={"display_name": "Attacker", "is_superadmin": "true"},
    )
    assert resp.status_code == 403


def test_auth_reconcile_blocks_extra_and_privileged_fields(client, app):
    """POST /api/auth/reconcile rejects privileged or unknown JSON keys."""
    with app.app_context():
        teacher = _make_user("reconcile_attacker@example.com", role="teacher")
        tid = teacher.id

    _login_as(client, type("U", (), {"id": tid})())
    resp = client.post(
        "/api/auth/reconcile",
        json={
            "email": "reconcile_attacker@example.com",
            "uuid": "12345678-abcd-efgh",
            "is_admin": True,
        },
    )
    assert resp.status_code == 403

    resp2 = client.post(
        "/api/auth/reconcile",
        json={
            "email": "reconcile_attacker@example.com",
            "uuid": "12345678-abcd-efgh",
            "unexpected_key": "value",
        },
    )
    assert resp2.status_code == 403


@pytest.mark.usefixtures("institutes_on")
def test_institute_invite_blocks_admin_role(client, app):
    """POST /institute/invite rejects role=admin or is_superadmin=true."""
    from app.services import InstituteService

    with app.app_context():
        owner = _make_user("inst_owner_sec@example.com", role="teacher", plan_type="center")
        InstituteService.create_institute("Sec Academy", owner.id)
        oid = owner.id

    _login_as(client, type("U", (), {"id": oid})())
    resp = client.post(
        "/institute/invite",
        data={"email": "friend@example.com", "role": "admin"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Static AST security gate: prevent future mass-assignment regressions
# ---------------------------------------------------------------------------

def test_no_unsafe_mass_assignment_patterns_in_codebase():
    """AST scan ensures no blueprint/app code unpacks dicts into User(**...) or raw setattr on users."""
    repo_root = Path(__file__).resolve().parent.parent
    scan_dirs = [repo_root / "app", repo_root / "blueprints"]
    violations = []

    for base_dir in scan_dirs:
        for py_file in base_dir.rglob("*.py"):
            if "__pycache__" in py_file.parts:
                continue
            rel = py_file.relative_to(repo_root).as_posix()
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel)

            for node in ast.walk(tree):
                # Check for User(**kwargs) dict unpacking
                if isinstance(node, ast.Call):
                    func_name = None
                    if isinstance(node.func, ast.Name):
                        func_name = node.func.id
                    elif isinstance(node.func, ast.Attribute):
                        func_name = node.func.attr

                    if func_name == "User":
                        for kw in node.keywords:
                            if kw.arg is None:
                                violations.append(
                                    f"{rel}:{node.lineno}: unsafe User(**...) dict unpacking"
                                )

                    # Check for raw setattr(current_user/user, ...) outside app/security.py
                    if func_name == "setattr" and rel != "app/security.py":
                        if node.args and isinstance(node.args[0], ast.Name):
                            target_name = node.args[0].id
                            if target_name in {"current_user", "user", "new_user", "teacher", "student_user", "parent_user"}:
                                violations.append(
                                    f"{rel}:{node.lineno}: raw setattr({target_name}, ...) outside app/security.py"
                                )

    assert not violations, "Mass-assignment anti-patterns found:\n" + "\n".join(violations)
