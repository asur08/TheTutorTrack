"""Institute join codes are shared openly (posters, WhatsApp groups) and can be
guessed, so a code alone must only ever *ask* to join. The institute admin
decides. Codes must also be long and random, and the lookup page must not let
a script try millions of codes."""
import pytest
from werkzeug.security import generate_password_hash

from app.extensions import db, limiter
from app.models import InstituteTeacher, User
from app.models.institute import InstituteJoinRequest
from app.services import InstituteService
from app.services.data_scoping_service import DataScopingService

PASSWORD = "Str0ng!Passw0rd"


def _teacher(username):
    t = User(username=username, password_hash=generate_password_hash(PASSWORD), role="teacher",
             is_verified=True, is_approved=True)
    db.session.add(t)
    db.session.commit()
    return t


@pytest.fixture()
def institute(app):
    owner = _teacher("owner@angle.test")
    inst = InstituteService.create_institute("Angle Tuition Center", owner.id)
    owner.primary_institute_id = inst.id
    db.session.commit()
    return inst


def _assert_only_pending_request(user_id, inst):
    user = db.session.get(User, user_id)
    assert user.primary_institute_id is None
    assert InstituteTeacher.query.filter_by(institute_id=inst.id, user_id=user_id).first() is None
    assert DataScopingService.scope_students(user).count() == 0
    req = InstituteJoinRequest.query.filter_by(institute_id=inst.id, user_id=user_id).one()
    assert req.status == "pending"


def test_join_codes_are_long_and_random(app):
    codes = [InstituteService.create_institute("Angle Tuition Center", _teacher(f"o{i}@t.test").id).join_code
             for i in range(30)]
    assert len(set(codes)) == 30
    for code in codes:
        prefix, suffix = code.split("-")
        assert prefix == "ANG"
        assert len(suffix) >= 8


def test_login_with_join_code_only_requests_membership(client, institute):
    stranger = _teacher("stranger@evil.test")
    client.post("/login", data={"username": stranger.username, "password": PASSWORD,
                                "join_code": institute.join_code})
    _assert_only_pending_request(stranger.id, institute)


def test_join_code_page_only_requests_membership(client, institute):
    stranger = _teacher("stranger2@evil.test")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(stranger.id)
    client.post("/institute/join-code", data={"join_code": institute.join_code})
    _assert_only_pending_request(stranger.id, institute)


def test_admin_approval_grants_membership(client, institute):
    stranger = _teacher("approved@ok.test")
    ok, _, req = InstituteService.create_join_request(institute.join_code, stranger.id)
    assert ok
    with client.session_transaction() as sess:
        sess["_user_id"] = str(institute.admin_user_id)
    client.post(f"/institute/requests/{req.id}/approve")
    assert db.session.get(User, stranger.id).primary_institute_id == institute.id


def test_non_teacher_cannot_request_to_join(institute):
    parent = User(username="parent@x.test", password_hash="x", role="parent")
    db.session.add(parent)
    db.session.commit()
    ok, msg, _ = InstituteService.create_join_request(institute.join_code, parent.id)
    assert ok is False
    assert "Only teachers can join" in msg


def test_join_code_lookup_is_rate_limited():
    """A script must not be able to try thousands of codes against the lookup page."""
    from app import create_app

    limited_app = create_app({"RATELIMIT_ENABLED": True, "RATELIMIT_STORAGE_URI": "memory://"})
    try:
        client = limited_app.test_client()
        statuses = [client.get("/api/auth/institute/lookup?code=ANG-ZZZZZZZZ").status_code
                    for _ in range(15)]
    finally:
        limiter.enabled = False  # the limiter is shared; leave it off for other tests
    assert statuses[0] == 404
    assert 429 in statuses
