"""Admin actions: impersonate, approve, suspend, delete, change role (audit point 20)."""
from app.models.user import AuditLog, User


def _user(db, name, **kw):
    kw.setdefault("role", "teacher")
    u = User(username=name, password_hash="x", is_verified=True, **kw)
    db.session.add(u)
    db.session.commit()
    return u


def _login(client, user_id):
    from flask import g
    g.pop("_login_user", None)
    with client.session_transaction() as s:
        s.clear()
        s["_user_id"] = str(user_id)


def _admin(db):
    return _user(db, "aa_admin@test.com", role="admin", is_superadmin=True, is_approved=True)


def test_non_admin_cannot_use_admin_actions(client, db):
    teacher = _user(db, "aa_plain@test.com", is_approved=True)
    victim = _user(db, "aa_victim@test.com", is_approved=False)
    _login(client, teacher.id)
    for url in (f"/api/admin/impersonate/{victim.id}", f"/admin/suspend_user/{victim.id}",
                f"/admin/delete_user/{victim.id}"):
        resp = client.post(url)
        assert resp.status_code == 302, url
    db.session.expire_all()
    v = db.session.get(User, victim.id)
    assert not v.is_suspended and v.account_status != "deleted"


def test_impersonate_is_logged_and_reversible(client, db):
    admin = _admin(db)
    target = _user(db, "aa_target@test.com", is_approved=True)
    _login(client, admin.id)
    resp = client.post(f"/api/admin/impersonate/{target.id}")
    assert resp.status_code == 302
    log = AuditLog.query.filter_by(action="admin_impersonate").one()
    assert log.user_id == admin.id and f"target_user_id={target.id}" in log.details
    with client.session_transaction() as s:
        assert s["impersonator_id"] == admin.id
        assert s["_user_id"] == str(target.id)

    resp = client.get("/admin/stop_impersonating")
    assert resp.status_code == 302 and "/admin/dashboard" in resp.headers["Location"]
    with client.session_transaction() as s:
        assert s["_user_id"] == str(admin.id)


def test_stop_impersonating_refuses_a_forged_non_admin(client, db):
    teacher = _user(db, "aa_forger@test.com", is_approved=True)
    other = _user(db, "aa_other@test.com", is_approved=True)
    _login(client, other.id)
    with client.session_transaction() as s:
        s["impersonator_id"] = teacher.id
    client.get("/admin/stop_impersonating")
    with client.session_transaction() as s:
        assert s.get("_user_id") == str(other.id)


def test_suspend_unsuspend(client, db):
    """New teachers need no approval (Jan 2027); the admin can still suspend."""
    admin = _admin(db)
    t = _user(db, "aa_teacher@test.com")
    _login(client, admin.id)
    assert client.post(f"/admin/approve_teacher/{t.id}").status_code == 404
    client.post(f"/admin/suspend_user/{t.id}")
    db.session.expire_all()
    t = db.session.get(User, t.id)
    assert t.is_suspended
    client.post(f"/admin/unsuspend_user/{t.id}")
    db.session.expire_all()
    assert not db.session.get(User, t.id).is_suspended


def test_superadmin_is_protected(client, db):
    admin = _admin(db)
    other_admin = _user(db, "aa_admin2@test.com", role="admin", is_superadmin=True)
    _login(client, admin.id)
    client.post(f"/admin/suspend_user/{other_admin.id}")
    resp = client.post(f"/admin/delete_user/{other_admin.id}")
    assert resp.status_code == 400
    client.post(f"/admin/update_role/{other_admin.id}", data={"role": "student"})
    db.session.expire_all()
    o = db.session.get(User, other_admin.id)
    assert not o.is_suspended and o.role == "admin" and o.account_status != "deleted"


def test_delete_user_anonymises(client, db):
    admin = _admin(db)
    t = _user(db, "aa_bye@test.com", display_name="Real Name")
    _login(client, admin.id)
    resp = client.post(f"/admin/delete_user/{t.id}")
    assert resp.status_code == 200 and resp.get_json()["success"]
    db.session.expire_all()
    t = db.session.get(User, t.id)
    assert t.account_status == "deleted"
    assert "aa_bye" not in t.username and t.display_name != "Real Name"
    assert t.is_suspended


def test_admin_cannot_delete_self(client, db):
    admin = _admin(db)
    _login(client, admin.id)
    assert client.post(f"/admin/delete_user/{admin.id}").status_code == 400


def test_update_role_validates(client, db):
    admin = _admin(db)
    t = _user(db, "aa_role@test.com")
    _login(client, admin.id)
    client.post(f"/admin/update_role/{t.id}", data={"role": "superuser"})
    db.session.expire_all()
    assert db.session.get(User, t.id).role == "teacher"
    client.post(f"/admin/update_role/{t.id}", data={"role": "parent"})
    db.session.expire_all()
    assert db.session.get(User, t.id).role == "parent"
